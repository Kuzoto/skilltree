#!/usr/bin/env python
"""E0b: routing accuracy of the embedding layer, and calibration of the no-match cutoff.

    srun --cpus-per-task=4 --mem=8G -t 20 .venv/bin/python scripts/eval_routing.py \
        [--tree trees/test-v1] [--queries evals/routing_queries.jsonl] [--out results/routing]

Query file (JSONL): {"query": str, "target": <leaf name> | null, "kind": "in" | "fact" | "ood"}
  in    a method-style request with a labelled target skill
  fact  a factual / web-search style query (the misuse seen in job 5020) -> should not match
  ood   a request for a skill the library does not have -> should not match

For each (embed depth x, top-k):
  hit@k   fraction of in-scope queries where one of the k matched entry-layer nodes is the
          target skill or one of its ancestors (the model can then reach it by traversal)
  steps   tool calls a perfect model needs after the query to load the target
For the cutoff, the best entry-layer cosine of every query is recorded, and a threshold
sweep reports in-scope recall vs. rejection of fact / ood queries.
Writes <out>/routing.json and prints markdown tables.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skilltree.embed import Embedder  # noqa: E402
from skilltree.navigator import Navigator  # noqa: E402
from skilltree.tree import SkillTree  # noqa: E402


def ancestors(node):
    while node is not None and node.parent is not None:
        yield node
        node = node.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default="trees/test-v1")
    ap.add_argument("--queries", default="evals/routing_queries.jsonl")
    ap.add_argument("--depths", default="1,2")
    ap.add_argument("--top-ks", default="1,2")
    ap.add_argument("--out", default="results/routing")
    ap.add_argument("--min-recall", type=float, default=0.95,
                    help="suggested cutoff keeps at least this in-scope recall")
    args = ap.parse_args()

    tree = SkillTree.load(args.tree)
    rows = [json.loads(l) for l in Path(args.queries).read_text().splitlines() if l.strip()]
    for r in rows:
        if r["target"] is not None and tree.get(r["target"]) is None:
            raise SystemExit(f"unknown target {r['target']!r}")
    emb = Embedder()
    report: dict = {"tree": str(Path(args.tree).resolve()), "embed_model": emb.model_name,
                    "n_queries": {k: sum(r["kind"] == k for r in rows) for k in ("in", "fact", "ood")},
                    "configs": []}

    print(f"# Routing on {args.tree} ({len(tree.leaves())} skills), model {emb.model_name}\n")
    print("| x | entry nodes | top-k | hit@k (in-scope) | mean steps to load | misroutes (first 3) |")
    print("|---|---|---|---|---|---|")
    for x in map(int, args.depths.split(",")):
        for k in map(int, args.top_ks.split(",")):
            nav = Navigator(tree, emb, embed_depth=x, top_k=k, min_score=0.0)
            hits, steps, misses, best = 0, [], [], []
            per_query = []
            for r in rows:
                ranked = nav._search(r["query"])
                best.append(ranked[0][1])
                rec = {**r, "matches": [(n.name, round(s, 4)) for n, s in ranked]}
                if r["kind"] == "in":
                    target = tree.get(r["target"])
                    chain = list(ancestors(target))
                    hit = next((n for n, _ in ranked if n in chain), None)
                    rec["hit"] = hit is not None
                    if hit is not None:
                        hits += 1
                        # leaf matched -> 1 call (parent=leaf); category -> one call per level below
                        steps.append(1 + max(0, target.depth - hit.depth - 1) if hit is not target else 1)
                    else:
                        misses.append(f"{r['query'][:40]!r}->{ranked[0][0].name}")
                per_query.append(rec)
            n_in = report["n_queries"]["in"]
            cfg = {"embed_depth": x, "top_k": k, "entry_nodes": len(nav.entries),
                   "hit_at_k": hits / n_in, "mean_steps": float(np.mean(steps)) if steps else None,
                   "queries": per_query}
            report["configs"].append(cfg)
            print(f"| {x} | {len(nav.entries)} | {k} | {hits}/{n_in} = {hits / n_in:.2f} | "
                  f"{cfg['mean_steps']:.2f} | {'; '.join(misses[:3])} |")

            if k == 1:
                kinds = np.array([r["kind"] for r in rows])
                best_a = np.array(best)
                cfg["best_score"] = {kd: [float(v) for v in best_a[kinds == kd]] for kd in ("in", "fact", "ood")}

    # cutoff sweep, per embed depth (top-k does not change the best score)
    print("\n# No-match cutoff (best entry-layer cosine)\n")
    for cfg in report["configs"]:
        if cfg["top_k"] != min(map(int, args.top_ks.split(","))) or "best_score" not in cfg:
            continue
        b = cfg["best_score"]
        fin, ffa, food = (np.array(b[k]) for k in ("in", "fact", "ood"))
        print(f"x={cfg['embed_depth']}: in {fin.min():.3f}..{fin.max():.3f} (median {np.median(fin):.3f}); "
              f"fact {ffa.min():.3f}..{ffa.max():.3f}; ood {food.min():.3f}..{food.max():.3f}\n")
        print("| cutoff | in-scope kept | fact rejected | ood rejected |")
        print("|---|---|---|---|")
        sweep = []
        for t in np.round(np.arange(0.30, 0.76, 0.025), 3):
            row = (float(t), float((fin >= t).mean()), float((ffa < t).mean()), float((food < t).mean()))
            sweep.append(row)
            print(f"| {t:.3f} | {row[1]:.2f} | {row[2]:.2f} | {row[3]:.2f} |")
        ok = [r for r in sweep if r[1] >= args.min_recall]
        suggest = max(ok, key=lambda r: (r[2] + r[3], r[0])) if ok else None
        cfg["sweep"] = sweep
        cfg["suggested_cutoff"] = suggest[0] if suggest else None
        if suggest:
            print(f"\nsuggested cutoff (in-scope kept >= {args.min_recall}): {suggest[0]:.3f} "
                  f"-> kept {suggest[1]:.2f}, fact rejected {suggest[2]:.2f}, ood rejected {suggest[3]:.2f}\n")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "routing.json").write_text(json.dumps(report, indent=1) + "\n")
    print(f"wrote {out / 'routing.json'}")


if __name__ == "__main__":
    main()
