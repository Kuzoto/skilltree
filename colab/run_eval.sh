#!/bin/bash
# Run an EvoSkill job on Colab (or any machine without Slurm). This is the same job as
# `scripts/submit.sh evoskill` on Frances, so every knob documented in
# scripts/sbatch_evoskill.sh works here too; it just runs in the foreground, with
# Colab-friendly defaults.
#
#   # tree mode on the test tree, model from colab/serve_vllm.sh (the default: free)
#   BENCH=seal-hard-aligned MODE=eval-baseline-test SKILL_VAL_RATIO=0.3 SEED_SKILLS=0 \
#   SKILL_MODE=tree SKILLTREE=trees/test-v1 \
#   VLLM_SERVED=qwen3.5-9b RUN_NAME=qwen3.5-9b_sealhard_tree_v1 bash colab/run_eval.sh
#
# Model sources:
#   VLLM_SERVED=<served>   default: a server started by colab/serve_vllm.sh
#                          (reads runs/vllm/<served>.node)
#   MODEL=<provider>/<id>  optional and PAID: an API provider listed in
#                          external/EvoSkill/opencode.json (key in .env)
# VLLM_MODEL (vLLM inside the job) needs apptainer and a cluster vLLM image, so it is
# cluster-only.
#
# Results land where they do on the cluster: results/evoskill/<RUN_NAME>/ (log, traces,
# skilltree-<mode>-local.jsonl tool-call log). Colab VMs are wiped on disconnect:
# copy results/ to Drive afterwards, e.g. RESULTS_TO=/content/drive/MyDrive/skilltree-results.

set -uo pipefail
SKILLTREE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export SKILLTREE_DIR

[ -n "${VLLM_MODEL:-}" ] && {
    echo "ERROR: VLLM_MODEL starts vLLM from an apptainer image, which Colab does not have." >&2
    echo "       Start it with colab/serve_vllm.sh and pass VLLM_SERVED=<served name> instead." >&2
    exit 1
}
if [ -n "${VLLM_SERVED:-}" ] && [ -z "${VLLM_MAX_MODEL_LEN:-}" ] \
    && [ -f "$SKILLTREE_DIR/runs/vllm/$VLLM_SERVED.maxlen" ]; then
    # opencode.json's output limit is derived from this; it must match the server's window
    export VLLM_MAX_MODEL_LEN="$(cat "$SKILLTREE_DIR/runs/vllm/$VLLM_SERVED.maxlen")"
fi

# Cluster defaults that do not exist on Colab
export USER="${USER:-$(id -un 2>/dev/null || echo colab)}"
export HF_HOME="${HF_HOME:-$HOME/.cache/huggingface}"
export PATH="$HOME/.local/bin:$HOME/.opencode/bin:$PATH"
# Colab VMs have few cores; the embedder's default of 4 threads is fine, fewer is ok
export SKILLTREE_EMBED_THREADS="${SKILLTREE_EMBED_THREADS:-2}"

bash "$SKILLTREE_DIR/scripts/sbatch_evoskill.sh"
RC=$?

if [ -n "${RESULTS_TO:-}" ]; then
    mkdir -p "$RESULTS_TO"
    cp -r "$SKILLTREE_DIR/results/." "$RESULTS_TO/" && echo "results copied to $RESULTS_TO"
fi
exit "$RC"
