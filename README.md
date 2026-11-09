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
external/EvoSkill/    submodule: Kuzoto/EvoSkill, branch `skilltree` (adds `skill_mode = "tree"`)
                      (.dataset, data_directories and .env are symlinks to ../../../EvoSkill)
colab/                the same jobs on Google Colab, without Slurm (see colab/README.md)
tests/                navigator / server tests (no model download needed)
```

## Requirements

Everything defaults to models **served locally with vLLM**, so runs cost nothing. API
providers (OpenRouter, Together, ...) work but are opt-in and paid; no script falls back
to one.

| | Version | Notes |
|---|---|---|
| Cluster | U-M CSE **Frances** (Slurm) | account `poesia`, partition `pdefault`, untyped `--gres=gpu:N`, at most 4 GPUs per user. Colab works too: `colab/README.md` |
| `opencode` CLI | **1.3.3** | EvoSkill's harness; EvoSkill was built against 1.3.3. Do not use 1.19.5: EvoSkill evals under it fail with `400 Bad Request` from `POST /session/<id>/message` after the model has run (jobs 4988, 5020, 2026-11-04). `curl -fsSL https://opencode.ai/install \| bash -s -- --version 1.3.3` installs to `~/.opencode/bin`; check with `opencode --version` |
| `uv` | 0.13+ | builds both venvs |
| Python | 3.12 (SkillTree needs ≥3.11, EvoSkill ≥3.12) | `uv` fetches it if missing |
| `git` | with submodule support | `external/EvoSkill` is a submodule |
| Apptainer | 1.5 (on the compute nodes only) | runs vLLM. It is not on the login node, so vLLM only starts inside jobs |
| vLLM image | `vllm-openai-*.sif` in `$SKILLFT_CONTAINERS` | Frances: `/coe-poesia/calvo/containers/vllm-openai-2026-11-02.sif` (vllm 0.33.0, Blackwell kernels). Or set `VLLM_CONTAINER` |
| `~/.skillft-site.sh` | | per-machine paths, shared with SkillFT; `scripts/lib/env.sh` sources it (see below) |
| `.env` | optional | `SERPER_API_KEY` for `SEARCH=serper` (else DuckDuckGo). Paid model keys only if you choose an API model. **Never commit it** |

Model weights and LoRA adapters are fetched or read inside jobs: weights go to `HF_HOME`
(on Turbo); adapters given as `models/<run>/adapter` are looked up under
`$SKILLFT_MODELS` first. The embedding model (`BAAI/bge-base-en-v1.5`, ~440 MB) is
downloaded into `HF_HOME` on first use.

## Setup

```bash
git clone --recurse-submodules git@github.com:Kuzoto/skilltree.git SkillTree
cd SkillTree
uv sync                                  # SkillTree venv (CPU torch, sentence-transformers)
(cd external/EvoSkill && uv sync)        # EvoSkill venv
.venv/bin/python -m pytest -q tests      # light; fine on the login node
```

Benchmark data is not in git. On Frances, `external/EvoSkill/{.dataset,data_directories,.env}`
are symlinks into the stand-alone EvoSkill checkout (`/z/calvo/research/EvoSkill`).
Elsewhere, copy or link them in yourself.

**Site file.** `~/.skillft-site.sh` sets the storage tiers and Slurm defaults; every
entry uses `${VAR:-default}`, so an exported value wins. The variables SkillTree reads:

| Variable | Frances value | Used for |
|---|---|---|
| `SKILLFT_SCRATCH` | `/z/calvo` | visible everywhere: repos, venvs, results |
| `SKILLFT_TURBO` | `/coe-poesia/calvo` | **job-only** (not mounted on the login node) |
| `HF_HOME` | `$SKILLFT_TURBO/hf` | model weights, embedder |
| `SKILLFT_MODELS` | `$SKILLFT_TURBO/skillft/models` | LoRA adapters |
| `SKILLFT_CONTAINERS` | `$SKILLFT_TURBO/containers` | vLLM `.sif` |
| `EVOSKILL_WEBSEARCH_CACHE` | `/z/calvo/skillft/cache/websearch` | web search cache shared with SkillFT runs |
| `SBATCH_ACCOUNT` / `SBATCH_PARTITION` | `poesia` / `pdefault` | `scripts/submit.sh` requires both |

The site file also exports `EVOSKILL_DIR` for the stand-alone EvoSkill, which has no tree
mode. SkillTree ignores it and always uses `external/EvoSkill`. To use another
tree-capable checkout, set `SKILLTREE_EVOSKILL_DIR`.

**Rules on Frances.** Run evals, vLLM and the organizer through `scripts/submit.sh`,
`sbatch` or `srun`, not on the login node. Anything under `/coe-poesia` is only visible
inside a job.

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
the tree does not see them. `MODE=eval-baseline-test` with `SKILL_VAL_RATIO=0.3` scores
the dataset's `val` split; `test` is never read and stays held out for the final
benchmark.

```bash
# Qwen3.5-9B served by vLLM inside the job (1 GPU), tree mode over the test tree
BENCH=seal-hard-aligned MODE=eval-baseline-test SKILL_VAL_RATIO=0.3 SEED_SKILLS=0 SKILL_SCOPE=project \
SKILL_MODE=tree SKILLTREE=trees/test-v1 \
VLLM_MODEL=Qwen/Qwen3.5-9B VLLM_GPUS=1 VLLM_MAX_MODEL_LEN=131072 \
RUN_NAME=qwen3.5-9b_sealhard_tree_v1 scripts/submit.sh evoskill

# flat Skill tool / injection baselines over exactly the same skills
SKILL_MODE=tool   SKILLS_FROM_TREE=trees/test-v1 ... scripts/submit.sh evoskill
SKILL_MODE=inject SKILLS_FROM_TREE=trees/test-v1 ... scripts/submit.sh evoskill

# with the SkillFT LoRA (rebased onto $SKILLFT_MODELS inside the job)
LORA_ADAPTER=models/qwen3.5-9b-skill-v2-assistant-16k/adapter LORA_NAME=skill-ft-16k ...

# rerun only the questions an earlier eval of this RUN_NAME left without an answer
CONTINUE=1 <same env as before> scripts/submit.sh evoskill

# all six {base, LoRA} x {tree, tool, inject} jobs at once
DRY_RUN=1 scripts/submit_test_tree_matrix.sh     # drop DRY_RUN=1 to submit
```

For a sweep, serve the model once and attach CPU-only clients (they skip the GPU queue):

```bash
VLLM_GPUS=1 VLLM_MAX_MODEL_LEN=131072 scripts/submit.sh vllm Qwen/Qwen3.5-9B qwen3.5-9b
VLLM_SERVED=qwen3.5-9b BENCH=... MODE=... scripts/submit.sh evoskill
```

`MODEL=<provider>/<model>` selects a paid API provider instead (e.g. `openrouter/...`,
key in `.env`). It is never chosen for you. `DRY_RUN=1` prints the `sbatch` line
without submitting.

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
| `SKILLTREE_MIN_SCORE` | `DEFAULT_MIN_SCORE` in `navigator.py` | no-match cutoff on the best entry-layer cosine; below it the tool says no skill matches |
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

It runs automatically after a successful `MODE=run` job when `ORGANIZE=1`, writing to
`trees/<RUN_NAME>` (or `ORGANIZE_OUT`). It names categories with **the same
vLLM-served model the run used**, and runs before the job's vLLM server is stopped. It
never calls a paid API by default. The endpoint is chosen in this order:

1. `--base-url` / `--model` / `--api-key`
2. `ORGANIZER_BASE_URL` / `ORGANIZER_MODEL` / `ORGANIZER_API_KEY`: a different organizer on
   purpose (a paid API needs its key here)
3. `--served NAME`: a `scripts/submit.sh vllm` server, found through `runs/vllm/NAME.node`
4. `VLLM_BASE_URL`: the EvoSkill job's own server (set by `sbatch_evoskill.sh`)
5. none of these: an error. Nothing is guessed.

If the model isn't given, it is `ORGANIZER_MODEL`, then the served name, then the first
model the server lists. For a LoRA run, `ORGANIZER_MODEL=<SERVED_NAME>` names with the base
model instead of the adapter. A run on a paid API skips organizing unless
`ORGANIZER_BASE_URL` is set.

Stand-alone, against a running server (embedding is CPU work, so use `srun`):

```bash
srun --cpus-per-task=4 --mem=8G -t 30 .venv/bin/skilltree organize \
    --run evoskill-runs/<run> --out trees/<name> --served qwen3.5-9b
```

To rebuild the hand-organized test tree: `.venv/bin/python scripts/build_test_tree.py --force`.

## Status / known limitations

- Use opencode 1.3.3. The skilltree tool itself works on both 1.3.3 and 1.19.5 (run
  directly with `opencode debug agent build --tool skilltree`, and end to end with
  `opencode run`), but EvoSkill evals under 1.19.5 fail with a 400 from opencode. A full
  EvoSkill eval in tree mode has not finished yet.
- Small models rarely call the tool on their own (the same holds for the flat Skill
  tool); the SkillFT LoRAs are the current lever.
- At x=1 the four top categories are broad, and one test query ("verify that a count or
  superlative answer is exhaustive") matched `answer-formatting` rather than
  `factual-research`. x=2 matched all six test queries. `SKILLTREE_TOP_K=2` is the other
  lever.
- Leaf skills are reachable by exact name through `parent`, so a model that guesses
  a name can skip the traversal. Names only appear in listings unless `SKILLTREE_NAMES`
  is set.
- Node embeddings are computed when the server starts (fine for hundreds of nodes).
  No persisted index yet.
