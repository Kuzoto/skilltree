#!/bin/bash
#SBATCH --job-name=skilltree-vllm
#SBATCH --account=llms-lab
#SBATCH --time=12:00:00
#SBATCH --partition=l40s_normal_q
#SBATCH --gres=gpu:l40s:4
#SBATCH --cpus-per-task=32
#SBATCH --mem=128G
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --output=job-outputs/vllm/vllm-%j.out
#SBATCH --error=job-outputs/vllm/vllm-%j.err

# Standalone, long-lived vLLM server (OpenAI-compatible) that OTHER jobs connect to.
# Writes runs/vllm/<served>.node = "host:port" so clients can discover the endpoint:
#
#   scripts/submit.sh vllm  /common/data/models/openai--gpt-oss-120b gpt-oss-120b
#   LORA_ADAPTER=models/gpt-oss-120b-skill-lora/adapter LORA_NAME=skill-ft \
#     scripts/submit.sh vllm /common/data/models/openai--gpt-oss-120b gpt-oss-120b
#   VLLM_GPUS=1 scripts/submit.sh vllm Qwen/Qwen3.5-9B qwen3.5-9b
#
# Then, from a client job:  VLLM_BASE_URL=$(cat runs/vllm/gpt-oss-120b.node) ...
# (sbatch_evoskill.sh / sbatch_skillopt.sh read the node file automatically when
#  VLLM_SERVED=<served> is set and VLLM_MODEL is not.)
#
# Args:  $1 model path or HF id   $2 served name (default: basename)   $3 port (default: random)
# Env:   VLLM_TP (default: #GPUs in the allocation)  VLLM_MAX_MODEL_LEN (32768)
#        LORA_ADAPTER (dir)  LORA_NAME (skill-ft)  TOOL_PARSER / REASONING_PARSER
#        VLLM_GPU_UTIL (0.90)  VLLM_EXTRA_ARGS  VLLM_CONTAINER (default: newest .sif)
#
# Prefer running the server inside the SAME job as the client (sbatch_evoskill.sh /
# sbatch_skillopt.sh with VLLM_MODEL=...) — a shared server that dies mid-run strands
# every client. Use this script when several short jobs need one big model.

set -uo pipefail

# Slurm runs a COPY of this script from its spool dir, so ${BASH_SOURCE[0]} is
# not the repo path — resolve the repo from SKILLTREE_DIR / SLURM_SUBMIT_DIR and
# only fall back to the script's own location when run outside Slurm.
for _c in "${SKILLTREE_DIR:-}" "${SLURM_SUBMIT_DIR:-}" \
          "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." 2>/dev/null && pwd)"; do
    if [ -n "$_c" ] && [ -f "$_c/scripts/lib/env.sh" ]; then SKILLTREE_DIR="$_c"; break; fi
done
[ -n "${SKILLTREE_DIR:-}" ] || { echo "ERROR: cannot locate the SkillTree repo; set SKILLTREE_DIR" >&2; exit 1; }
export SKILLTREE_DIR
cd "$SKILLTREE_DIR"
source "$SKILLTREE_DIR/scripts/lib/env.sh"
source "$SKILLTREE_DIR/scripts/lib/vllm.sh"

MODEL="${1:?Usage: $0 <model_path> [served_name] [port]}"
SERVED="${2:-$(skilltree_model_tag "$MODEL")}"
PORT="${3:-$(skilltree_free_port)}"
NGPU="$(nvidia-smi -L 2>/dev/null | wc -l)"
VLLM_TP="${VLLM_TP:-${NGPU:-1}}"
VLLM_MAX_MODEL_LEN="${VLLM_MAX_MODEL_LEN:-32768}"
LORA_ADAPTER="${LORA_ADAPTER:-}"
LORA_NAME="${LORA_NAME:-skill-ft}"

mkdir -p job-outputs/vllm
skilltree_load_env
skilltree_setup_paths
skilltree_vllm_module

skilltree_banner "SkillTree vLLM server"
kv Model "$MODEL"
kv Served "$SERVED"
kv LoRA "${LORA_ADAPTER:-none}${LORA_ADAPTER:+ (as $LORA_NAME)}"
kv Port "$PORT"
kv TP "$VLLM_TP  (GPUs visible: $NGPU)"
kv "Max len" "$VLLM_MAX_MODEL_LEN"
kv Node "$(hostname)"
echo

cleanup() {
    echo "Shutting down vLLM..."
    skilltree_vllm_stop
    rm -f "$SKILLTREE_DIR/runs/vllm/${SERVED}.node"
    skilltree_cleanup_cache
}
trap cleanup EXIT

skilltree_vllm_start "$MODEL" "$SERVED" "$PORT" "$VLLM_TP" "$VLLM_MAX_MODEL_LEN" "$LORA_ADAPTER" "$LORA_NAME"
skilltree_vllm_wait "$PORT" "$VLLM_LAST_PID" || exit 1
skilltree_vllm_write_nodefile "$SERVED" "$PORT"

echo
echo "Endpoint: http://$(hostname):$PORT/v1"
echo "Client jobs: VLLM_SERVED=$SERVED (auto-reads runs/vllm/$SERVED.node)"
echo "Server stays up until the job ends (scancel $SLURM_JOB_ID to stop)."
wait "$VLLM_LAST_PID"
