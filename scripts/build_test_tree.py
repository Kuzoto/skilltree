"""Build the hand-organized test tree (trees/test-v1) from existing evolved skills.

    .venv/bin/python scripts/build_test_tree.py [--out trees/test-v1] [--force]

Each leaf is copied unchanged from a finished EvoSkill run's program branch (read with
`git archive`, so the source runs are not touched). Categories and their descriptions
are written by hand here. That keeps this tree independent of the organizer, so the
tool and the organizer can be tested separately.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from skilltree.organizer.organize import _node_md, extract_run_skills  # noqa: E402
from skilltree.tree import NODE_FILE, SkillTree  # noqa: E402

RESEARCH = Path.home() / "research"
DA = RESEARCH / "deep_agents" / ".evoskill-runs"
FT = RESEARCH / "SkillFT" / "evoskill-runs"

# skill name -> (run dir, program)
SOURCES = {
    "search-up-to-date-facts": (DA / "qwen3.5-9b_seal-0_v1", "iter-skill-5"),
    "enhanced-websearch-and-synthesis": (DA / "gpt-oss-120b_frames_v2", "iter-skill-1"),
    "research-completion-checker": (DA / "minimax-m2.7_frames_v1", "iter-skill-2"),
    "fact-verification": (DA / "glm-5.1_seal-0_v1", "iter-skill-2"),
    "factual-precision-checker": (DA / "minimax-m2.7_seal-0_v1", "iter-skill-15"),
    "numeric-fact-verification": (FT / "gpt-oss-120b_sealqa_v1", "iter-skill-1"),
    "answer-validation": (FT / "gpt-oss-120b_sealhard_tool_v1", "iter-skill-1"),
    "superlative-comparative-claim-verifier": (DA / "minimax-m2.7_seal-0_v1", "iter-skill-15"),
    "quantitative-verification": (DA / "sonnet-4.5_seal-0_v1", "iter-skill-3"),
    "false-premise-handling": (DA / "GLM-5.2_seal_v1", "iter-skill-11"),
    "pre-commitment-verification": (DA / "GLM-5.2_seal_v1", "iter-skill-11"),
    "coding-solution-structure": (DA / "glm-5.1_livecodebench_v6_v1", "iter-skill-9"),
    "competitive-programming-output-hygiene": (DA / "GLM-5.2_livecodebench_v1", "iter-skill-13"),
    "graph-state-modeling": (DA / "minimax-m2.7_livecodebench_v6_v1", "iter-skill-10"),
    "code-testing": (DA / "sonnet-4.5_livecodebench_v6_v1", "iter-skill-3"),
    "code-execution-verification": (DA / "minimax-m2.7_livecodebench_v6_v1", "iter-skill-10"),
    "economic-math": (FT / "gpt-oss-120b_officeqa_tool_v5", "iter-skill-8"),
    "json-output-format": (DA / "glm-5.1_frames_v1", "iter-skill-12"),
    "final-answer-discipline": (DA / "GLM-5.2_seal_v1", "iter-skill-11"),
}

# (name, description, children); a str child is a leaf skill from SOURCES
TREE = ("test-v1", "Hand-organized test library of evolved skills (SealQA, FRAMES, LiveCodeBench, OfficeQA).", [
    ("factual-research",
     "Answering factual and research questions: searching the web for current sources, "
     "verifying names, numbers, dates and superlatives, and checking a question's premise before answering.", [
        ("web-research",
         "Searching the web effectively: finding current, authoritative sources, combining results "
         "for multi-constraint questions, and not giving up on a search too early.",
         ["search-up-to-date-facts", "enhanced-websearch-and-synthesis", "research-completion-checker"]),
        ("claim-verification",
         "Cross-checking a specific fact or number found during research against independent "
         "sources before using it in the final answer.",
         ["fact-verification", "factual-precision-checker", "numeric-fact-verification", "answer-validation"]),
        ("quantitative-and-superlative-claims",
         "Answering questions about extremes, counts and comparisons (most, first, largest, how many), "
         "and date or numeric calculations, where the answer must be exhaustive.",
         ["superlative-comparative-claim-verifier", "quantitative-verification"]),
        ("premise-and-commitment-checks",
         "Last checks before committing to a factual answer: whether the question's premise is false, "
         "and whether the key claim is plausible.",
         ["false-premise-handling", "pre-commitment-verification"]),
    ]),
    ("programming",
     "Writing and checking code for programming problems: competitive programming, LeetCode-style "
     "tasks, stdin/stdout programs, and algorithm design.", [
        ("solution-writing",
         "Structuring a programming solution: stdin/class templates, complete runnable output, "
         "and modeling techniques such as graph state expansion.",
         ["coding-solution-structure", "competitive-programming-output-hygiene", "graph-state-modeling"]),
        ("testing-and-verification",
         "Running code against the given and extra test cases before submitting it.",
         ["code-testing", "code-execution-verification"]),
    ]),
    ("financial-and-economic-analysis",
     "Financial and economic calculations from reports and tables: growth rates, ratios, "
     "inflation adjustment, unit and precision handling.",
     ["economic-math"]),
    ("answer-formatting",
     "Producing the final answer in the required form: valid JSON output, precision, and a "
     "bounded reasoning budget before answering.",
     ["json-output-format", "final-answer-discipline"]),
])


def write(node, path: Path, extracted: dict[tuple[Path, str], Path]) -> None:
    name, description, children = node
    path.mkdir(parents=True, exist_ok=True)
    (path / NODE_FILE).write_text(_node_md(name, description))
    for child in children:
        if isinstance(child, str):
            run, program = SOURCES[child]
            shutil.copytree(extracted[(run, program)] / child, path / child)
        else:
            write(child, path / child[0], extracted)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[1] / "trees" / "test-v1")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.out.exists():
        if not args.force:
            sys.exit(f"{args.out} exists (use --force)")
        shutil.rmtree(args.out)
    with TemporaryDirectory() as tmp:
        extracted = {}
        for i, key in enumerate(sorted(set(SOURCES.values()))):
            extracted[key] = extract_run_skills(key[0], key[1], Path(tmp) / str(i))
        # Write the root's children into args.out itself (the root is the tree dir).
        write(TREE, args.out, extracted)
    tree = SkillTree.load(args.out)
    print(f"wrote {args.out}: {len(tree.nodes())} nodes, {len(tree.leaves())} skills")
    print(tree.render())


if __name__ == "__main__":
    main()
