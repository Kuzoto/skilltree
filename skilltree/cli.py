"""skilltree command line.

  skilltree show      TREE [--descriptions]           print the tree
  skilltree call      TREE [--query Q] [--parent P] [--child C] [--embed-depth X]
  skilltree describe  TREE [--names none|top|all]     tool description for the model
  skilltree fingerprint TREE                          content hash (eval cache key)
  skilltree organize  ...                             build a tree from EvoSkill runs
  skilltree serve                                     JSONL server (used by the opencode tool)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from .navigator import DEFAULT_MIN_SCORE, Navigator, tool_description
from .tree import SkillTree


def fingerprint(tree_path: str | Path) -> str:
    """Hash of every file in the tree, so evals over different trees never share a cache."""
    root = Path(tree_path).resolve()
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            h.update(str(p.relative_to(root)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["organize"]:  # own parser; argparse REMAINDER drops leading --options
        from .organizer.organize import main as organize
        return organize(argv[1:])

    ap = argparse.ArgumentParser(prog="skilltree")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("show")
    p.add_argument("tree")
    p.add_argument("--descriptions", action="store_true")

    p = sub.add_parser("call")
    p.add_argument("tree")
    p.add_argument("--query")
    p.add_argument("--parent")
    p.add_argument("--child")
    p.add_argument("--embed-depth", type=int, default=int(os.environ.get("SKILLTREE_EMBED_DEPTH", "1")))
    p.add_argument("--top-k", type=int, default=int(os.environ.get("SKILLTREE_TOP_K", "1")))
    p.add_argument("--min-score", type=float,
                   default=float(os.environ.get("SKILLTREE_MIN_SCORE", DEFAULT_MIN_SCORE)))
    p.add_argument("--meta", action="store_true", help="also print the call metadata")

    p = sub.add_parser("describe")
    p.add_argument("tree")
    p.add_argument("--names", default=os.environ.get("SKILLTREE_NAMES", "none"),
                   choices=["none", "top", "all"])
    p.add_argument("--embed-depth", type=int, default=int(os.environ.get("SKILLTREE_EMBED_DEPTH", "1")))
    p.add_argument("--examples", action="store_true",
                   default=os.environ.get("SKILLTREE_EXAMPLES", "0") == "1",
                   help="append a worked search -> load example (SKILLTREE_EXAMPLES=1)")

    p = sub.add_parser("fingerprint")
    p.add_argument("tree")

    sub.add_parser("serve")
    sub.add_parser("organize", help="build a tree from EvoSkill runs (see: skilltree organize -h)")

    args = ap.parse_args(argv)

    if args.cmd == "show":
        tree = SkillTree.load(args.tree)
        print(f"{tree.root.path}  ({len(tree.nodes())} nodes, {len(tree.leaves())} skills)")
        print(tree.render(descriptions=args.descriptions))
    elif args.cmd == "call":
        tree = SkillTree.load(args.tree)
        embedder = None
        if args.query:
            from .embed import Embedder
            embedder = Embedder()
        nav = Navigator(tree, embedder, embed_depth=args.embed_depth, top_k=args.top_k,
                        min_score=args.min_score)
        res = nav.call(args.query, args.parent, args.child)
        print(res.output)
        if args.meta:
            print("\n" + json.dumps(res.meta, indent=2), file=sys.stderr)
    elif args.cmd == "describe":
        print(tool_description(SkillTree.load(args.tree), names=args.names,
                               embed_depth=args.embed_depth, examples=args.examples))
    elif args.cmd == "fingerprint":
        print(fingerprint(args.tree))
    elif args.cmd == "serve":
        from .server import main as serve
        serve()


if __name__ == "__main__":
    main()
