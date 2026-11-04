#!/bin/bash
# Start a vLLM server on the Colab GPU, in the background, for colab/run_eval.sh to use.
# Replaces scripts/sbatch_vllm_server.sh, which needs Slurm and an apptainer vLLM image.
#
#   bash colab/serve_vllm.sh Qwen/Qwen3.5-9B qwen3.5-9b      # start, wait until ready
#   bash colab/serve_vllm.sh stop qwen3.5-9b                  # stop it
#
# Then: VLLM_SERVED=qwen3.5-9b bash colab/run_eval.sh
#
# Writes runs/vllm/<served>.node ("localhost:port", read by the eval script like on the cluster),
# runs/vllm/<served>.maxlen, .pid and .log. vLLM is installed into colab/.vllm-venv on
# first use (several GB, a few minutes). Tool-call / reasoning parsers per model family
# come from scripts/lib/vllm.sh, the same as on the cluster.
#
# Env: VLLM_MAX_MODEL_LEN (32768)  VLLM_PORT (8000)  VLLM_GPU_UTIL (0.90)  VLLM_EXTRA_ARGS
#      TOOL_PARSER / REASONING_PARSER / QWEN_THINKING  VLLM_VERSION (pip spec, default latest)
#
# Memory: Qwen3.5-9B in bf16 is ~19GB of weights, so it needs an A100 (40/80GB) or L4
# (24GB, with a shorter VLLM_MAX_MODEL_LEN). A T4 (16GB, no bf16) cannot hold it.

set -euo pipefail
SKILLTREE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export SKILLTREE_DIR PATH="$HOME/.local/bin:$PATH"
source "$SKILLTREE_DIR/scripts/lib/env.sh"
source "$SKILLTREE_DIR/scripts/lib/vllm.sh"
NODE_DIR="$SKILLTREE_DIR/runs/vllm"
mkdir -p "$NODE_DIR"

if [ "${1:-}" = stop ]; then
    served="${2:?usage: serve_vllm.sh stop <served>}"
    if [ -f "$NODE_DIR/$served.pid" ]; then
        kill "$(cat "$NODE_DIR/$served.pid")" 2>/dev/null && echo "stopped $served" || echo "$served was not running"
    fi
    rm -f "$NODE_DIR/$served".{node,pid,maxlen}
    exit 0
fi

MODEL="${1:?usage: serve_vllm.sh <model path or HF id> [served name]}"
SERVED="${2:-$(skilltree_model_tag "$MODEL")}"
PORT="${VLLM_PORT:-8000}"
MAXLEN="${VLLM_MAX_MODEL_LEN:-32768}"
VENV="$SKILLTREE_DIR/colab/.vllm-venv"

if [ ! -x "$VENV/bin/vllm" ]; then
    echo "Installing vLLM into $VENV (first run only)..."
    uv venv --python 3.12 "$VENV"
    uv pip install --python "$VENV/bin/python" "vllm${VLLM_VERSION:+==$VLLM_VERSION}"
fi

skilltree_vllm_family_defaults "$MODEL"
args=(serve "$MODEL" --served-model-name "$SERVED" --host 127.0.0.1 --port "$PORT"
      --max-model-len "$MAXLEN" --gpu-memory-utilization "${VLLM_GPU_UTIL:-0.90}"
      --dtype "${VLLM_DTYPE:-auto}" --trust-remote-code --enable-prefix-caching)
[ "$TOOL_PARSER" != none ] && args+=(--enable-auto-tool-choice --tool-call-parser "$TOOL_PARSER")
[ "$REASONING_PARSER" != none ] && args+=(--reasoning-parser "$REASONING_PARSER")
args+=("${VLLM_FAMILY_ARGS[@]}")
# shellcheck disable=SC2206
[ -n "${VLLM_EXTRA_ARGS:-}" ] && args+=(${VLLM_EXTRA_ARGS})

LOG="$NODE_DIR/$SERVED.log"
echo "vllm ${args[*]}"
echo "log: $LOG"
nohup "$VENV/bin/vllm" "${args[@]}" > "$LOG" 2>&1 &
PID=$!
echo "$PID" > "$NODE_DIR/$SERVED.pid"

if ! skilltree_vllm_wait "$PORT" "$PID" "${VLLM_WAIT_S:-1800}"; then
    tail -30 "$LOG"
    exit 1
fi
echo "localhost:$PORT" > "$NODE_DIR/$SERVED.node"
echo "$MAXLEN" > "$NODE_DIR/$SERVED.maxlen"
echo "Ready. Evaluate with: VLLM_SERVED=$SERVED bash colab/run_eval.sh"
