#!/usr/bin/env python3
"""Replay real skilltree queries against different search spaces, offline (CPU only).

Reads the `query` calls from skilltree call logs (SKILLTREE_LOG jsonl files written
during evals) and scores each query, with the same embedder the tool uses, against:

  depth1  the top-level categories (what SKILLTREE_EMBED_DEPTH=1 searches)
  depth2  the second-layer nodes   (SKILLTREE_EMBED_DEPTH=2)
  leaves  every skill
  all     every node at once

For each space and threshold it prints how many queries would match (best cosine >=
threshold), and the best-scoring node names, so we can tell whether no-match comes
from the query (fails everywhere) or from searching too coarse a layer.

Usage: replay_tree_queries.py --tree trees/test-v1 LOG.jsonl [LOG.jsonl ...]
       [--thresholds 0.45,0.50,0.55] [--show 15] [--json out.json]

       replay_tree_queries.py --tree trees/test-v1 --write-from TRACE_DIR \
           --query-url http://host:port/v1 --query-model Qwen3.5-9B
         writes SKILLTREE_QUERY=task queries (skilltree/query_writer.py) for every question
         in an eval trace dir (batch-*/*.json) and scores those instead of logged queries.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skilltree.embed import Embedder  # noqa: E402
from skilltree.query_writer import QueryWriter  # noqa: E402
from skilltree.tree import SkillTree  # noqa: E402


def load_queries(paths: list[str]) -> list[dict]:
    out = []
    for p in paths:
        for line in open(p):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("query"):
                out.append({"log": Path(p).parent.name, "query": rec["query"],
                            "live_action": rec.get("action")})
    return out


def write_queries(trace_dir: str, url: str, model: str) -> list[dict]:
    w = QueryWriter("task", url=url, model=model)
    seen, out = set(), []
    for f in sorted(Path(trace_dir).glob("batch-*/*.json")):
        try:
            question = json.loads(f.read_text()).get("question")
        except ValueError:
            continue
        if not question or question in seen:
            continue
        seen.add(question)
        q, meta = w.write(session=None, task=question, context=None, agent_query=None)
        if q is None:
            print(f"writer failed: {meta.get('query_error')}", file=sys.stderr)
            continue
        out.append({"log": "written:task", "query": q, "live_action": None, "question": question[:80]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logs", nargs="*")
    ap.add_argument("--write-from", default=None, help="eval trace dir: write task-mode queries for its questions")
    ap.add_argument("--query-url", default=None)
    ap.add_argument("--query-model", default=None)
    ap.add_argument("--tree", default="trees/test-v1")
    ap.add_argument("--thresholds", default="0.45,0.50,0.55")
    ap.add_argument("--show", type=int, default=15, help="queries to list with their best matches")
    ap.add_argument("--json", default=None, help="write per-query scores here")
    a = ap.parse_args()

    qs = write_queries(a.write_from, a.query_url, a.query_model) if a.write_from else load_queries(a.logs)
    if not qs:
        sys.exit("no query calls in the given logs")
    tree = SkillTree.load(a.tree)
    emb = Embedder()
    spaces = {
        "depth1": tree.entry_layer(1),
        "depth2": tree.entry_layer(2),
        "leaves": tree.leaves(),
        "all": [n for n in tree.nodes() if n.depth >= 1],
    }
    qv = emb.encode([q["query"] for q in qs], query=True)
    best: dict[str, list[tuple[str, float]]] = {}
    for name, nodes in spaces.items():
        nv = emb.encode([n.description or n.name for n in nodes])
        s = qv @ nv.T
        idx = s.argmax(1)
        best[name] = [(nodes[i].name, float(s[k, i])) for k, i in enumerate(idx)]

    ths = [float(t) for t in a.thresholds.split(",")]
    by_log: dict[str, int] = {}
    for q in qs:
        by_log[q["log"]] = by_log.get(q["log"], 0) + 1
    print(f"{len(qs)} queries from {len(by_log)} log(s): " + ", ".join(f"{k} ({v})" for k, v in by_log.items()))
    print(f"tree {a.tree}: " + ", ".join(f"{k} {len(v)} nodes" for k, v in spaces.items()))
    live_nm = sum(q["live_action"] == "no_match" for q in qs)
    print(f"live runs: {live_nm}/{len(qs)} no-match\n")
    print(f"{'space':8s} " + " ".join(f"match@{t:.2f}" for t in ths) + "   median best score")
    for name in spaces:
        sc = np.array([s for _, s in best[name]])
        cells = " ".join(f"{(sc >= t).sum():>4d} ({100 * (sc >= t).mean():4.1f}%)" for t in ths)
        print(f"{name:8s} {cells}   {np.median(sc):.3f}")
    rescued = sum(best["depth1"][k][1] < ths[0] <= max(best[s][k][1] for s in ("depth2", "leaves"))
                  for k in range(len(qs)))
    print(f"\nno match at depth1 but a match at depth2 or a leaf (@{ths[0]:.2f}): {rescued}/{len(qs)}")

    if a.show:
        print(f"\nfirst {a.show} queries (best node: score) depth1 | depth2 | leaves")
        for k, q in enumerate(qs[: a.show]):
            row = " | ".join(f"{best[s][k][0]}: {best[s][k][1]:.2f}" for s in ("depth1", "depth2", "leaves"))
            print(f"- {q['query'][:70]!r}\n    {row}")
    if a.json:
        Path(a.json).write_text(json.dumps([
            dict(q, **{s: {"node": best[s][k][0], "score": round(best[s][k][1], 4)} for s in spaces})
            for k, q in enumerate(qs)], indent=1))


if __name__ == "__main__":
    main()
