# SkillTree

Early test version of **SkillTree**, a hierarchical skill invoker. Instead of putting
every skill in the prompt (inject) or listing every skill in a flat `Skill` tool
description (tool), the agent gets one `skilltree` tool over a skill tree:

- **Shallow layers (depth 1..x)** are reached by **embedding search**. The model
  describes the skill it needs and the tool returns the closest category. Following
  SkillFlow (arXiv:2504.06188): bge-base-en-v1.5, description-only node embeddings.
- **Deeper layers** are traversed **by the model**: it lists a category's children,
  checks a single child, and loads a skill by name.

Skill content and execution are held fixed, so the three delivery modes (`tool`,
`inject`, `tree`) can be compared on accuracy and token use. They are run through a
modified EvoSkill (`external/EvoSkill`).

## Layout

```
skilltree/            Python package
  tree.py             load a tree from disk (NODE.md categories, SKILL.md leaves)
  embed.py            CPU bi-encoder (sentence-transformers)
  navigator.py        tool semantics: SkillTree(query?, parent?, child?)
  server.py           JSON-lines server that the opencode tool talks to
  organizer/          build a tree from finished EvoSkill runs (cluster + LLM naming)
  cli.py              `skilltree show|call|describe|fingerprint|organize|serve`
opencode/tool/skilltree.ts   opencode custom tool (thin bridge to skilltree.server)
trees/test-v1/        hand-organized test tree (19 evolved skills, depth 3)
scripts/              sbatch / vLLM / run-scaffolding scripts (from SkillFT) + build_test_tree.py
configs/evoskill/     config.toml template, per-benchmark task.md, opencode plugins
external/EvoSkill/    copy of the EvoSkill fork with `skill_mode = "tree"` added
                      (.dataset, data_directories and .env are symlinks to ~/research/EvoSkill)
tests/                navigator / server tests (no model download needed)
```

## Setup

```bash
uv sync                                  # SkillTree venv (CPU torch, sentence-transformers)
(cd external/EvoSkill && uv sync)        # EvoSkill venv
.venv/bin/python -m pytest -q tests
```

`.env` holds the API keys (ARC etc.). The scripts load it, then `external/EvoSkill/.env`.
The embedding model is cached under `HF_HOME` (jobs use `/projects/llms-lab/hub`, where
`BAAI/bge-base-en-v1.5` has already been downloaded).

## The tool

```
skilltree(query?: str, parent?: str, child?: str)
```

1. **Resolve the starting node**
   - `query` given: embed it and take the closest node in the entry layer. The entry
     layer is every node at depth x, plus leaves on branches that end above depth x.
   - `parent` given at depth >= x: start from that node.
   - otherwise: return an error asking for a `query`. Broad categories cannot be
     paged through.
2. **Answer from the starting node**
   - `child` given: return only that child. A child that is a skill is loaded in full.
   - the starting node is a skill: load it in full.
   - otherwise: list the node's children.

Listings use opencode's own Skill-tool format (`## Available Skills` /
`- **name**: description`, with categories marked `(category, N entries)`). Loaded
skills use opencode's `<skill_content>` block. The tool description contains no node
names by default. `SKILLTREE_NAMES=top|all` adds the entry layer or the full name tree,
for the ablation where the model can skip the traversal.

Try it from the shell:

```bash
.venv/bin/skilltree show trees/test-v1 --descriptions
.venv/bin/skilltree call trees/test-v1 --query "verify a superlative or count claim" --meta
.venv/bin/skilltree call trees/test-v1 --parent quantitative-and-superlative-claims
.venv/bin/skilltree call trees/test-v1 --parent superlative-comparative-claim-verifier
```

## Running evals in tree mode

Tree mode is eval-only. The evolution loop writes flat skills to `.claude/skills`, and
the tree does not see them.

```bash
# test tree, gpt-oss-120b via ARC (CPU job)
BENCH=sealqa MODE=eval-test MODEL=arc/gpt-oss-120b SKILL_MODE=tree SKILLTREE=trees/test-v1 \
RUN_NAME=gpt-oss-120b_sealqa_tree_v1 scripts/submit.sh evoskill

# same run dir, flat Skill tool / injection baselines
SKILL_MODE=tool   ... scripts/submit.sh evoskill
SKILL_MODE=inject ... scripts/submit.sh evoskill
```

`scripts/evoskill_new_run.sh` sets up the run dir for tree mode. It links the tree as
`<run>/.skilltree`, installs `.opencode/tool/skilltree.ts`, and renders the tool
description. In tree mode EvoSkill withdraws opencode's built-in `skill` tool, replaces
the Skill-tool prompt hint with a skilltree one, and adds a hash of the tree to the eval
cache key.

| Knob | Default | |
|---|---|---|
| `SKILLTREE` | (required) | tree directory |
| `SKILLTREE_EMBED_DEPTH` | 1 | x: layers 1..x are reached only by embedding search |
| `SKILLTREE_TOP_K` | 1 | entry-layer matches merged per query |
| `SKILLTREE_NAMES` | none | none / top / all names in the tool description |
| `SKILLTREE_EMBED_MODEL` | BAAI/bge-base-en-v1.5 | any sentence-transformers model |
| `SKILLTREE_EMBED_THREADS` | 4 | torch CPU threads (uncapped torch was ~400x slower on a busy node) |
| `SKILLTREE_LOG` | `results/evoskill/<run>/skilltree-<mode>-<job>.jsonl` | one line per tool call |

## Organizer

The organizer builds a tree from EvoSkill output, outside EvoSkill. For each run it
takes the best frontier program's skills, reading them from git so the run checkout is
untouched. It embeds their descriptions, splits any group with more than
`--max-children` skills using ward clustering, and has an LLM name and describe each
new category (one call per split, which may also move clear misfits). The result has
the same layout as the hand-built tree.

```bash
.venv/bin/skilltree organize --run evoskill-runs/<run> [--run ...] [--skills-dir DIR] \
    --out trees/<name> [--max-children 6] [--no-llm]
```

It runs automatically after a successful `MODE=run` job when `ORGANIZE=1`, writing
to `trees/<RUN_NAME>` (or `ORGANIZE_OUT`). The LLM is any OpenAI-compatible endpoint:
`ORGANIZER_MODEL` / `ORGANIZER_BASE_URL` / `ORGANIZER_API_KEY`, falling back to ARC
`gpt-oss-120b`.

To rebuild the hand-organized test tree: `.venv/bin/python scripts/build_test_tree.py --force`.

## Status / known limitations

- Smoke-tested with `opencode run` against ARC gpt-oss-120b; a full EvoSkill eval in
  tree mode has not been run yet.
- At x=1 the four top categories are broad, and one test query ("verify that a count or
  superlative answer is exhaustive") matched `answer-formatting` rather than
  `factual-research`. x=2 matched all six test queries. `SKILLTREE_TOP_K=2` is the other
  lever.
- Leaf skills are reachable by exact name through `parent`, so a model that guesses
  a name can skip the traversal. Names only appear in listings unless `SKILLTREE_NAMES`
  is set.
- Node embeddings are computed when the server starts (fine for hundreds of nodes).
  No persisted index yet.
