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

With SKILLTREE_QUERY=traverse|traverse-flat, a call that starts a search is answered by a
traverser subagent (skilltree/traverser.py) that selects one skill and returns it in full.

With SKILLTREE_PICK_AFTER_LIST=1, a search (`query`, after any harness rewrite) that comes
right after a listing in the same session opens the listed entry closest to the query, as
if the model had called it with `parent`; logged with meta.via = "pick_after_list".

Every call is also appended to $SKILLTREE_LOG (JSONL) when that is set.
"""

from __future__ import annotations

import json
import os
import sys
import time

from .navigator import from_env
from .query_writer import QueryWriter, mode_from_env
from .traverser import MODES as TRAVERSE_MODES, Traverser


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
        traverser = Traverser(nav, query_mode) if query_mode in TRAVERSE_MODES else None
        writer = QueryWriter(query_mode) if query_mode in ("task", "context") else None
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
    # SKILLTREE_PICK_AFTER_LIST=1: session -> entries its latest call listed
    pick_after_list = os.environ.get("SKILLTREE_PICK_AFTER_LIST", "0") == "1"
    last_listing: dict[str, list[str]] = {}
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
            session = req.get("session")
            if traverser is not None and (query or not parent):
                res = traverser.run(session=session, task=req.get("task"),
                                    context=req.get("context"), agent_query=query)
                extra = {"task_chars": len(req.get("task") or ""),
                         "context_chars": len(req.get("context") or "")}
            else:
                if writer is not None and (query or not parent):
                    written, extra = writer.write(session=session, task=req.get("task"),
                                                  context=req.get("context"), agent_query=query)
                    extra.update(task_chars=len(req.get("task") or ""), context_chars=len(req.get("context") or ""))
                    if written:
                        query, parent = written, None  # a fresh search, as if the model asked for it
                listed = last_listing.get(session) if pick_after_list and session else None
                if query and listed:
                    # A search right after a listing: open the listed entry closest to the query
                    # instead of searching from the root again (models re-search rather than load).
                    best, scores = nav.pick(query, listed)
                    res = nav.call(None, best, None, rank_query=query)
                    res.meta.update(query=query, via="pick_after_list", pick_scores=scores)
                else:
                    res = nav.call(query, parent, req.get("child"),
                                   rank_query=None if query else last_query.get(session))
                if query and session:
                    last_query[session] = query  # ranks later `parent` listings of this question
                if session:
                    if res.meta.get("action") == "list":
                        last_listing[session] = list(res.meta.get("returned") or [])
                    else:
                        last_listing.pop(session, None)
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
