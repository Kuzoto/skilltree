"""Long-lived SkillTree process driven over stdin/stdout, one JSON object per line.

The opencode tool (opencode/tool/skilltree.ts) starts one of these per opencode
server, so the embedder loads once and each call is a single CPU forward pass.

  -> {"ready": true, "nodes": N, "entries": M, ...}        once, after loading
  <- {"id": 1, "query": "...", "parent": "...", "child": "...", "session": "..."}
  -> {"id": 1, "output": "...", "meta": {...}}

Every call is also appended to $SKILLTREE_LOG (JSONL) when that is set.
"""

from __future__ import annotations

import json
import os
import sys
import time

from .navigator import from_env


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
    except Exception as e:  # report instead of dying silently, so the tool can say why
        send({"ready": False, "error": f"{type(e).__name__}: {e}"})
        return
    send({
        "ready": True,
        "tree": str(nav.tree.root.path),
        "nodes": len(nav.tree.nodes()),
        "entries": len(nav.entries),
        "embed_depth": nav.embed_depth,
        "model": getattr(nav.embedder, "model_name", None),
        "load_seconds": round(time.time() - t0, 2),
    })

    log_path = os.environ.get("SKILLTREE_LOG")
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
            res = nav.call(req.get("query"), req.get("parent"), req.get("child"))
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
