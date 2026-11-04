#!/usr/bin/env python
"""E0: static context cost of each skill-delivery mode, in model tokens. No LLM calls.

    srun --cpus-per-task=4 --mem=8G -t 20 .venv/bin/python scripts/static_context_cost.py \
        [--tree trees/test-v1] [--tokenizer Qwen/Qwen3.5-9B] [--out results/static_cost]

Counts what each mode puts in front of the model, using the same text the harnesses build:
  inject  EvoSkill's "## Active Skills" section: every SKILL.md in full (skill_mode.py
          build_skill_section), sent with EVERY model call of every question
  tool    opencode 1.19.5's <available_skills> system context (name + description of
          every skill) plus the Skill tool's description, sent with every call;
          loading a skill adds its <skill_content> block once
  tree    the skilltree tool description only (no skill names), sent with every call;
          reaching a skill adds a query listing, any intermediate listings, and the load
"Per call" is the fixed prefix on each model request; "to load one skill" adds the tool
outputs a perfect traversal needs. Multiply the per-call prefix by turns/question (from
scripts/summarize_tokens.py) for the per-question cost.
"""

from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skilltree.navigator import Navigator, tool_description  # noqa: E402
from skilltree.tree import SkillTree  # noqa: E402

# opencode 1.19.5, Skill tool description and the system-context block that lists skills
OPENCODE_SKILL_TOOL = "\n".join([
    "Load a specialized skill when the task at hand matches one of the available skills in the system context.",
    "",
    "Use this tool to inject the skill's instructions and resources into the current conversation. The output "
    "may contain detailed workflow guidance as well as references to scripts, files, etc. in the same "
    "directory as the skill.",
    "",
    "The skill name must match one of the available skills in the system context.",
])


def opencode_skill_context(skills: list[tuple[str, str]]) -> str:
    lines = ["Skills provide specialized instructions and workflows for specific tasks.",
             "Use the skill tool to load a skill when a task matches its description.",
             "<available_skills>"]
    for name, desc in sorted(skills):
        lines += ["  <skill>", f"    <name>{name}</name>", f"    <description>{desc}</description>", "  </skill>"]
    lines.append("</available_skills>")
    return "\n".join(lines)


def evoskill_inject_section(skills: list[tuple[str, str]]) -> str:
    parts = ["\n\n## Active Skills\nThe following skills are ALREADY ACTIVE and their full instructions are "
             "reproduced below. Apply every skill relevant to the question directly — do not look them up, "
             "and do not call any tool to retrieve them.\n"]
    for name, text in skills:
        parts.append(f"\n<skill name=\"{name}\">\n{text}\n</skill>\n")
    return "".join(parts)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tree", default="trees/test-v1")
    ap.add_argument("--tokenizer", default="Qwen/Qwen3.5-9B")
    ap.add_argument("--queries", default="evals/routing_queries.jsonl",
                    help="in-scope queries used to measure listing sizes")
    ap.add_argument("--embed-depth", type=int, default=1)
    ap.add_argument("--out", default="results/static_cost")
    args = ap.parse_args()

    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(args.tokenizer)

    def n(text: str) -> int:
        return len(tok.encode(text, add_special_tokens=False))

    tree = SkillTree.load(args.tree)
    leaves = tree.leaves()
    full = [(l.name, (l.path / "SKILL.md").read_text(encoding="utf-8").strip()) for l in sorted(leaves, key=lambda x: x.name)]
    desc = [(l.name, l.description) for l in leaves]

    nav = Navigator(tree, None, embed_depth=args.embed_depth)
    loads = {l.name: n(nav.call(parent=l.name).output) for l in leaves}
    # listing sizes: every non-leaf node's listing (what `parent=<category>` returns)
    cat_listing = {c.name: n(nav._listing(c.children, {}, header=None).output)
                   for c in tree.nodes() if not c.is_leaf and c.parent is not None}

    # perfect traversal cost per leaf at this embed depth: query listing of its entry node,
    # listings of each category between the entry node and the leaf, then the load
    entries = set(id(e) for e in nav.entries)
    trav = {}
    for l in leaves:
        chain, node = [], l
        while node is not None and id(node) not in entries:
            chain.append(node)
            node = node.parent
        entry = node
        # the query result: the entry node's children (or the entry leaf itself)
        cost = n(nav._listing_for_matches([(entry, 1.0)], {}).output) + loads[l.name]
        between = chain[1:] if entry is not l else []
        for c in between:  # categories strictly between the entry node and the leaf
            cost += cat_listing[c.name]
        trav[l.name] = {"calls": 2 + len(between), "tokens": cost}

    tree_desc = tool_description(tree, names="none", embed_depth=args.embed_depth)
    res = {
        "tree": str(Path(args.tree).resolve()), "tokenizer": args.tokenizer,
        "skills": len(leaves), "embed_depth": args.embed_depth,
        "per_call_prefix": {
            "inject": n(evoskill_inject_section(full)),
            "tool": n(opencode_skill_context(desc)) + n(OPENCODE_SKILL_TOOL),
            "tree": n(tree_desc),
            "tree_names_all": n(tool_description(tree, names="all", embed_depth=args.embed_depth)),
        },
        "skill_load_tokens": {"mean": st.mean(loads.values()), "min": min(loads.values()),
                              "max": max(loads.values()), "per_skill": loads},
        "category_listing_tokens": cat_listing,
        "tree_tokens_to_load_one_skill": {"mean": st.mean(t["tokens"] for t in trav.values()),
                                          "per_skill": trav},
    }
    p = res["per_call_prefix"]
    mean_load = res["skill_load_tokens"]["mean"]
    print(f"# Static context cost, {args.tree} ({len(leaves)} skills), tokenizer {args.tokenizer}\n")
    print("| mode | fixed prefix per model call | + to load one skill (mean) |")
    print("|---|---|---|")
    print(f"| inject | {p['inject']} | 0 (already in prompt) |")
    print(f"| tool | {p['tool']} | {mean_load:.0f} (one Skill call) |")
    print(f"| tree (x={args.embed_depth}) | {p['tree']} | {res['tree_tokens_to_load_one_skill']['mean']:.0f} (query + listings + load) |")
    print(f"| tree, names=all (ablation) | {p['tree_names_all']} | {mean_load:.0f} |")
    print(f"\nskill sizes: {res['skill_load_tokens']['min']}..{res['skill_load_tokens']['max']} tokens "
          f"(mean {mean_load:.0f}); category listings: "
          f"{min(cat_listing.values())}..{max(cat_listing.values())} tokens")
    tree_load = res["tree_tokens_to_load_one_skill"]["mean"]
    for turns in (5, 20):
        # skill loaded on the first call; its content (and the traversal outputs) are then
        # part of the conversation re-sent with every later call (no prefix caching)
        print(f"over {turns} model calls, one skill loaded on call 1: inject {p['inject'] * turns:,}, "
              f"tool {(p['tool'] + mean_load) * turns:,.0f}, tree {(p['tree'] + tree_load) * turns:,.0f} "
              "prompt tokens (no caching)")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "static_cost.json").write_text(json.dumps(res, indent=1) + "\n")
    print(f"\nwrote {out / 'static_cost.json'}")


if __name__ == "__main__":
    main()
