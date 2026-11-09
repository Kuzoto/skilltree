# Running SkillTree on Colab

These scripts run the same EvoSkill jobs as `scripts/submit.sh` on the Frances cluster,
without Slurm. The default model source is a vLLM server on the Colab GPU, which costs
nothing; API providers are optional and paid.

| Frances | Colab |
|---|---|
| `scripts/submit.sh evoskill` | `bash colab/run_eval.sh` (same env knobs, runs in the foreground) |
| `scripts/submit.sh vllm ...` / `VLLM_MODEL=...` | `bash colab/serve_vllm.sh <model> <served>`, then `VLLM_SERVED=<served>` |
| (optional, paid) `MODEL=openrouter/...` | the same: an API provider from `external/EvoSkill/opencode.json`, key in `.env` |

## What you need

- **A GPU runtime** to serve the model. Qwen3.5-9B needs an A100, or an L4 with a
  shorter context (`VLLM_MAX_MODEL_LEN=16384`). A T4 can't hold it. (Only paid
  API-model runs work on a CPU runtime.)
- **The benchmark data** in Google Drive, by default under `MyDrive/skilltree-data/`:
  `.dataset/` (EvoSkill CSVs, e.g. `seal-hard-aligned.csv`) and, for OfficeQA only,
  `data_directories/`. Ask for a copy. The data is not in git.
- **`SkillTree/.env`** (optional): `SERPER_API_KEY` for `SEARCH=serper` (without it,
  search falls back to DuckDuckGo), and `OPENROUTER_API_KEY` / `TOGETHER_AI_API_KEY` only
  if you choose a paid API model.

## Notebook cells

```python
from google.colab import drive
drive.mount('/content/drive')
```

If the repos are private, give git a GitHub token first: a fine-grained token with read
access to `Kuzoto/skilltree` and `Kuzoto/EvoSkill`, stored in Colab's Secrets panel as
`GH_TOKEN`:

```python
from google.colab import userdata
import subprocess
subprocess.run(["git", "config", "--global", f"url.https://{userdata.get('GH_TOKEN')}@github.com/.insteadOf",
                "https://github.com/"], check=True)
```

```bash
%%bash
cd /content
git clone --recurse-submodules https://github.com/Kuzoto/skilltree.git SkillTree
cp /content/drive/MyDrive/skilltree-data/.env SkillTree/.env    # if you keep it there
bash SkillTree/colab/setup.sh
```

Serve the model on the Colab GPU (the first run installs vLLM, which takes a few minutes):

```bash
%%bash
cd /content/SkillTree
VLLM_MAX_MODEL_LEN=32768 bash colab/serve_vllm.sh Qwen/Qwen3.5-9B qwen3.5-9b
```

Evaluate in tree mode, then the flat-tool and injection baselines on the same items.
`MODE=eval-baseline-test` with `SKILL_VAL_RATIO=0.3` scores the dataset's `val` split
and never reads `test`, which stays held out for the final benchmark:

```bash
%%bash
cd /content/SkillTree
COMMON="BENCH=seal-hard-aligned MODE=eval-baseline-test SKILL_VAL_RATIO=0.3 SEED_SKILLS=0 SKILL_SCOPE=project \
  SEARCH=serper DISABLE_TOOLS=question CONCURRENCY=2 TIMEOUT_SECONDS=1800 TOOL_TURN_LIMIT=50 \
  VLLM_SERVED=qwen3.5-9b RESULTS_TO=/content/drive/MyDrive/skilltree-results"
env $COMMON SKILL_MODE=tree SKILLTREE=trees/test-v1 RUN_NAME=qwen3.5-9b_sealhard_tree_v1 bash colab/run_eval.sh
env $COMMON SKILL_MODE=tool SKILLS_FROM_TREE=trees/test-v1 RUN_NAME=qwen3.5-9b_sealhard_tool_v1 bash colab/run_eval.sh
env $COMMON SKILL_MODE=inject SKILLS_FROM_TREE=trees/test-v1 RUN_NAME=qwen3.5-9b_sealhard_inject_v1 bash colab/run_eval.sh
```

`RESULTS_TO` copies `results/` to Drive when the job ends. Colab deletes everything
else on disconnect.

## Notes

- **Re-run `setup.sh` after every runtime restart.** Installs under `/root` don't
  survive a restart.
- **Long evals may not finish.** Colab disconnects idle or long sessions, so a full
  benchmark can be cut off. Start with a few questions: set `DATASET_PATH` to a small
  CSV with the same columns, including `split`.
- **Stop the model server** with `bash colab/serve_vllm.sh stop qwen3.5-9b`. Its log is
  `runs/vllm/qwen3.5-9b.log`.
