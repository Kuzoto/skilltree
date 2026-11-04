#!/bin/bash
# Resource-aware sbatch wrapper for SkillTree jobs.
#
#   scripts/submit.sh evoskill [extra sbatch flags...]
#   scripts/submit.sh vllm <model_path> [served_name] [port] [-- extra sbatch flags...]
#
# Picks partition / GPUs / CPUs / memory from the environment so the same job
# script serves both GPU (in-job vLLM) and CPU (API-provider) runs:
#
#   VLLM_MODEL set            -> GPU job. VLLM_GPUS (default 4)
#   VLLM_MODEL unset          -> CPU job (model comes from an already-running vLLM
#                                server via VLLM_SERVED, or — paid — an API provider)
#   VLLM_GPU_TYPE             only where Slurm is configured with GPU types (ARC:
#                                l40s | a100 | h200). Frances exposes no type, so
#                                leave it unset and --gres comes out as gpu:N.
#   SBATCH_TIME  (12:00:00)   SBATCH_MEM  SBATCH_CPUS  SBATCH_PARTITION  SBATCH_GRES
#                             override any derived value
#   SBATCH_ACCOUNT            Slurm account; from ~/.skillft-site.sh
#   JOB_NAME                  default: RUN_NAME or target
#   DRY_RUN=1                 print the sbatch command without submitting
#
# All environment variables are exported to the job (sbatch --export=ALL).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLTREE_DIR="$(cd "$HERE/.." && pwd)"
cd "$SKILLTREE_DIR"
# For SBATCH_ACCOUNT / SBATCH_PARTITION and the per-machine data paths, which are
# exported to the job by --export=ALL.
# shellcheck source=/dev/null
[ -f "${SKILLFT_SITE:-$HOME/.skillft-site.sh}" ] && . "${SKILLFT_SITE:-$HOME/.skillft-site.sh}"

TARGET="${1:?Usage: $0 <evoskill|vllm> [args...]}"; shift
case "$TARGET" in
    evoskill) SCRIPT="scripts/sbatch_evoskill.sh"; SCRIPT_ARGS=() ;;
    vllm)
        SCRIPT="scripts/sbatch_vllm_server.sh"
        SCRIPT_ARGS=()
        while [ $# -gt 0 ] && [ "$1" != "--" ]; do SCRIPT_ARGS+=("$1"); shift; done
        [ "${1:-}" = "--" ] && shift
        [ ${#SCRIPT_ARGS[@]} -ge 1 ] || { echo "vllm needs <model_path>"; exit 1; }
        export VLLM_MODEL="${SCRIPT_ARGS[0]}" ;;
    *) echo "unknown target: $TARGET"; exit 1 ;;
esac

GPU_JOB=0
[ -n "${VLLM_MODEL:-}" ] && GPU_JOB=1

if [ "$GPU_JOB" = 1 ]; then
    N="${VLLM_GPUS:-4}"
    T="${VLLM_GPU_TYPE:-}"
    case "$T" in
        "")   PER_GPU_MEM=96 ;;   # Frances: RTX PRO 6000 Blackwell, 96 GB, untyped
        l40s) PER_GPU_MEM=32 ;;
        a100) PER_GPU_MEM=60 ;;
        h200) PER_GPU_MEM=100 ;;
        *) echo "unknown VLLM_GPU_TYPE=$T (l40s|a100|h200, or empty for untyped)"; exit 1 ;;
    esac
    # A cluster whose GPUs carry no Slurm type rejects --gres=gpu:<type>:N.
    if [ -n "$T" ]; then
        PARTITION="${SBATCH_PARTITION:-${T}_normal_q}"
        GRES="${SBATCH_GRES:-gpu:${T}:${N}}"
    else
        PARTITION="${SBATCH_PARTITION:?set SBATCH_PARTITION (see ~/.skillft-site.sh)}"
        GRES="${SBATCH_GRES:-gpu:${N}}"
    fi
    CPUS="${SBATCH_CPUS:-$((8 * N))}"
    MEM="${SBATCH_MEM:-$((PER_GPU_MEM * N))G}"
    export VLLM_TP="${VLLM_TP:-$N}"
else
    PARTITION="${SBATCH_PARTITION:-normal_q}"
    GRES=""
    CPUS="${SBATCH_CPUS:-8}"
    MEM="${SBATCH_MEM:-16G}"
fi

NAME="${JOB_NAME:-${RUN_NAME:-skilltree-$TARGET}}"
FLAGS=(
    --account="${SBATCH_ACCOUNT:?set SBATCH_ACCOUNT (see ~/.skillft-site.sh)}"
    --job-name="$NAME"
    --partition="$PARTITION"
    --cpus-per-task="$CPUS"
    --mem="$MEM"
    --time="${SBATCH_TIME:-12:00:00}"
    --export=ALL
)
[ -n "$GRES" ] && FLAGS+=(--gres="$GRES")

# Slurm does not create the log directory; make the one the script's #SBATCH --output names.
LOG_DIR="$(dirname "$(sed -n 's/^#SBATCH --output=//p' "$SCRIPT" | head -1)")"
mkdir -p "${LOG_DIR:-job-outputs}"
echo "sbatch ${FLAGS[*]} $* $SCRIPT ${SCRIPT_ARGS[*]:-}"
if [ "$GPU_JOB" = 1 ]; then
    echo "  (GPU job: $GRES on $PARTITION, TP=$VLLM_TP${T:+, type $T})"
else
    echo "  (CPU job on $PARTITION — model via API provider / external vLLM)"
fi
[ "${DRY_RUN:-0}" = 1 ] && exit 0
exec sbatch "${FLAGS[@]}" "$@" "$SCRIPT" "${SCRIPT_ARGS[@]}"
