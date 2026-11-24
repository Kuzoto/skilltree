"""Long-lived SkillTree process driven over stdin/stdout, one JSON object per line.

The opencode tool (opencode/tool/skilltree.ts) starts one of these per opencode
server, so the embedder loads once and each call is a single CPU forward pass.

  -> {"ready": true, "nodes": N, "entries": M, ...}        once, after loading
  <- {"id": 1, "query": "...", "parent": "...", "child": "...", "session": "...",
       "task": "...", "context": "..."}            (task/context only with SKILLTREE_QUERY=task|context)
  -> {"id": 1, "output": "...", "meta": {...}}

With SKILLTREE_QUERY=task|context, a call that starts a search (a `query`, or no
`parent` at all) gets a query written by the harness (skilltree/query_writer.py)
instead of the model's; calls with `parent` are unchanged.

Every call is also appended to $SKILLTREE_LOG (JSONL) when that is set.
"""

from __future__ import annotations

import json
import os
import sys
import time

from .navigator import from_env
from .query_writer import QueryWriter, mode_from_env


def main() -> None:
    # Anything a library prints must not corrupt the protocol stream.
    out = sys.stdout
    sys.stdout = sys.stderr

    def send(obj: dict) -> None:
        out.write(json.dumps(obj) + "\n")
        out.flush()

    t0 = time.time()
    try:
        nav = from_env()
        query_mode = mode_from_env()
        writer = QueryWriter(query_mode) if query_mode != "model" else None
    except Exception as e:  # report instead of dying silently, so the tool can say why
        send({"ready": False, "error": f"{type(e).__name__}: {e}"})
        return
    send({
        "ready": True,
        "tree": str(nav.tree.root.path),
        "nodes": len(nav.tree.nodes()),
        "entries": len(nav.entries),
        "embed_depth": nav.embed_depth,
        "query_mode": query_mode,
        "listing": nav.listing,
        "model": getattr(nav.embedder, "model_name", None),
        "load_seconds": round(time.time() - t0, 2),
    })

    log_path = os.environ.get("SKILLTREE_LOG")
    last_query: dict[str, str] = {}  # session -> query of its latest search
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if req.get("ping"):  # warm-up from the tool at load; not a model call
            send({"id": req.get("id"), "output": "", "meta": {"action": "ping"}})
            continue
        t = time.time()
        try:
            query, parent, extra = req.get("query"), req.get("parent"), {}
            if writer is not None and (query or not parent):
                written, extra = writer.write(session=req.get("session"), task=req.get("task"),
                                              context=req.get("context"), agent_query=query)
                extra.update(task_chars=len(req.get("task") or ""), context_chars=len(req.get("context") or ""))
                if written:
                    query, parent = written, None  # a fresh search, as if the model asked for it
            session = req.get("session")
            res = nav.call(query, parent, req.get("child"),
                           rank_query=None if query else last_query.get(session))
            if query and session:
                last_query[session] = query  # ranks later `parent` listings of this question
            res.meta.update(extra)
            reply = {"id": req.get("id"), "output": res.output, "meta": res.meta}
        except Exception as e:
            reply = {"id": req.get("id"), "output": f"Error: SkillTree failed: {e}",
                     "meta": {"action": "crash", "error": repr(e)}}
        reply["meta"]["ms"] = round((time.time() - t) * 1000, 1)
        reply["meta"]["chars"] = len(reply["output"])
        send(reply)
        if log_path:
            try:
                with open(log_path, "a") as f:
                    f.write(json.dumps({"ts": time.time(), "session": req.get("session"),
                                        **reply["meta"]}) + "\n")
            except OSError:
                pass


if __name__ == "__main__":
    main()
