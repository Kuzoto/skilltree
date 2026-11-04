#!/bin/bash
# vLLM serving helpers for SkillTree sbatch scripts (apptainer + ARC containers).
# Source after lib/env.sh:
#   source "$(dirname "${BASH_SOURCE[0]}")/lib/vllm.sh"
#
# Functions:
#   skilltree_vllm_container            -> echo newest $SKILLFT_CONTAINERS/*.sif (or $VLLM_CONTAINER)
#   skilltree_vllm_family_defaults MODEL -> set TOOL_PARSER / REASONING_PARSER / VLLM_FAMILY_ARGS
#                                        for the model family unless already set
#   skilltree_vllm_start MODEL SERVED PORT [TP] [MAXLEN] [LORA_ADAPTER] [LORA_NAME]
#                                     -> start server in background; appends pid to VLLM_PIDS
#   skilltree_vllm_wait PORT PID [TIMEOUT_S] -> block until /v1/models answers (or server dies)
#   skilltree_vllm_stop                 -> kill every server started by this shell
#   skilltree_vllm_write_nodefile SERVED PORT -> runs/vllm/<served>.node = "host:port"
#   skilltree_vllm_read_nodefile SERVED -> echo "http://host:port/v1" from a node file
#   skilltree_ensure_opencode_model JSON SERVED [PROVIDER] [CONTEXT] [OUTPUT]
#                                     -> add a model entry to an opencode.json provider block
#
# Tunables (env): VLLM_GPU_UTIL (0.90) VLLM_EXTRA_ARGS (appended verbatim)
#                 VLLM_MAX_LORA_RANK (64) TOOL_PARSER REASONING_PARSER ("none" disables)

VLLM_PIDS=()

skilltree_vllm_module() {
    # ARC ships apptainer as a module; Frances has it on PATH inside a job and
    # not at all on the login node. Try the modules, then check for the binary.
    if command -v module >/dev/null 2>&1; then
        module reset >/dev/null 2>&1 || true
        module load apptainer/1.4.0 >/dev/null 2>&1 || module load vLLM >/dev/null 2>&1 || true
    fi
    command -v apptainer >/dev/null 2>&1 || die "apptainer not found on $(hostname).
  On Frances apptainer exists on the compute nodes only, so this has to run in a
  job: sbatch scripts/<this-script>.sh (or srun). There is no apptainer module."
}

# Newest vLLM .sif: our own build dir first, then ARC's shared container trees.
skilltree_vllm_container() {
    local c="${VLLM_CONTAINER:-}" d
    if [ -z "$c" ]; then
        for d in "${SKILLFT_CONTAINERS:-}" /common/containers/vllm /common/containers; do
            [ -n "$d" ] && [ -d "$d" ] || continue
            c="$(ls -t "$d"/vllm-openai-*.sif 2>/dev/null | head -1)"
            [ -n "$c" ] && break
        done
    fi
    [ -n "$c" ] && [ -f "$c" ] || die "no vLLM container found.
  Looked in: ${SKILLFT_CONTAINERS:-(unset)}, /common/containers/vllm, /common/containers
  Build one with: sbatch scripts/sbatch_build_vllm_sif.sh
  Or point VLLM_CONTAINER at an existing .sif."
    echo "$c"
}

# Per-family tool-call / reasoning parsers (names verified against the
# 2026-09 ARC container: vllm.tool_parsers / vllm.reasoning registries).
skilltree_vllm_family_defaults() {
    local model="$1" lower
    lower="$(echo "$model" | tr '[:upper:]' '[:lower:]')"
    VLLM_FAMILY_ARGS=()
    case "$lower" in
        *gpt-oss*|*gptoss*)
            TOOL_PARSER="${TOOL_PARSER:-openai}"
            REASONING_PARSER="${REASONING_PARSER:-openai_gptoss}" ;;
        *qwen3*)
            TOOL_PARSER="${TOOL_PARSER:-qwen3_coder}"
            REASONING_PARSER="${REASONING_PARSER:-qwen3}"
            VLLM_FAMILY_ARGS=(--default-chat-template-kwargs "{\"enable_thinking\": ${QWEN_THINKING:-true}}") ;;
        *glm*)
            TOOL_PARSER="${TOOL_PARSER:-glm47}"
            REASONING_PARSER="${REASONING_PARSER:-glm47}" ;;
        *kimi-k3*|*kimi_k3*)
            TOOL_PARSER="${TOOL_PARSER:-kimi_k3}"
            REASONING_PARSER="${REASONING_PARSER:-kimi_k3}" ;;
        *kimi*)
            TOOL_PARSER="${TOOL_PARSER:-kimi_k2}"
            REASONING_PARSER="${REASONING_PARSER:-kimi_k2}" ;;
        *minimax-m3*|*minimax_m3*)
            TOOL_PARSER="${TOOL_PARSER:-minimax_m3}"
            REASONING_PARSER="${REASONING_PARSER:-minimax_m3}" ;;
        *minimax*)
            TOOL_PARSER="${TOOL_PARSER:-minimax_m2}"
            REASONING_PARSER="${REASONING_PARSER:-minimax_m2}" ;;
        *deepseek-v4*|*deepseek_v4*)
            TOOL_PARSER="${TOOL_PARSER:-deepseek_v4}"
            REASONING_PARSER="${REASONING_PARSER:-deepseek_v4}" ;;
        *)
            TOOL_PARSER="${TOOL_PARSER:-hermes}"
            REASONING_PARSER="${REASONING_PARSER:-none}" ;;
    esac
    export TOOL_PARSER REASONING_PARSER
}

skilltree_vllm_start() {
    local model="$1" served="$2" port="$3"
    local tp="${4:-1}" maxlen="${5:-32768}" lora_adapter="${6:-}" lora_name="${7:-skill-ft}"
    local util="${VLLM_GPU_UTIL:-0.90}"
    # opencode sizes max_tokens from the model's `output` limit in opencode.json; vLLM
    # pre-reserves that against --max-model-len, so the two must agree (see below).
    export VLLM_SERVED_MAX_LEN="$maxlen"
    local container; container="$(skilltree_vllm_container)"

    skilltree_vllm_family_defaults "$model"

    local args=(
        "$model"
        --served-model-name "$served"
        --host 0.0.0.0 --port "$port"
        --tensor-parallel-size "$tp"
        --max-model-len "$maxlen"
        --gpu-memory-utilization "$util"
        --dtype "${VLLM_DTYPE:-auto}"
        --trust-remote-code
        --enable-prefix-caching
    )
    if [ "$TOOL_PARSER" != "none" ]; then
        args+=(--enable-auto-tool-choice --tool-call-parser "$TOOL_PARSER")
    fi
    if [ "$REASONING_PARSER" != "none" ]; then
        args+=(--reasoning-parser "$REASONING_PARSER")
    fi
    args+=("${VLLM_FAMILY_ARGS[@]}")
    if [ -n "$lora_adapter" ]; then
        lora_adapter="$(skilltree_resolve_adapter "$lora_adapter")"
        [ -d "$lora_adapter" ] || die "LoRA adapter dir not found: $lora_adapter"
        lora_adapter="$(cd "$lora_adapter" && pwd)"
        args+=(--enable-lora --max-lora-rank "${VLLM_MAX_LORA_RANK:-64}"
               --lora-modules "${lora_name}=${lora_adapter}")
    fi
    # shellcheck disable=SC2206
    [ -n "${VLLM_EXTRA_ARGS:-}" ] && args+=(${VLLM_EXTRA_ARGS})

    echo "  vLLM: $container"
    echo "  vllm serve ${args[*]}"

    # apptainer aborts when a --bind source does not exist, and these differ per
    # site: /common and /projects are ARC's, the Turbo root is Frances'. Bind
    # whatever is actually present.
    local binds=(--bind /tmp --bind "$HOME") d
    for d in /common/data/models /projects /scratch /localscratch \
             "$(skilltree_turbo_root)" "$SKILLFT_SCRATCH"; do
        [ -n "$d" ] && [ -d "$d" ] || continue
        case " ${binds[*]} " in *" $d "*) continue ;; esac
        binds+=(--bind "$d")
    done

    apptainer exec --nv --cleanenv --containall "${binds[@]}" --ipc \
        --pwd "$PWD" \
        --env TMPDIR=/tmp --env HF_HOME="$HF_HOME" --env XDG_CACHE_HOME="$XDG_CACHE_HOME" \
        --env VLLM_CACHE_ROOT="${VLLM_CACHE_ROOT:-$JOB_CACHE/vllm}" \
        --env TORCH_HOME="$TORCH_HOME" --env TORCHINDUCTOR_CACHE_DIR="$TORCHINDUCTOR_CACHE_DIR" \
        ${CUDA_VISIBLE_DEVICES:+--env CUDA_VISIBLE_DEVICES="$CUDA_VISIBLE_DEVICES"} \
        "$container" vllm serve "${args[@]}" &
    local pid=$!
    VLLM_PIDS+=("$pid")
    VLLM_LAST_PID="$pid"
    echo "  started pid=$pid port=$port served=$served"
}

skilltree_vllm_wait() {
    local port="$1" pid="$2" timeout="${3:-2400}" waited=0
    echo "Waiting for vLLM on port $port (timeout ${timeout}s)..."
    until curl -sf "http://localhost:$port/v1/models" > /dev/null 2>&1; do
        if ! kill -0 "$pid" 2>/dev/null; then
            echo "ERROR: vLLM server (pid $pid) died during startup — see the job .err log" >&2
            return 1
        fi
        if [ "$waited" -ge "$timeout" ]; then
            echo "ERROR: vLLM did not come up within ${timeout}s" >&2
            return 1
        fi
        sleep 15; waited=$((waited + 15))
    done
    echo "vLLM is UP on port $port after ~${waited}s"
    curl -s "http://localhost:$port/v1/models" | python3 -c \
        'import json,sys; print("  models:", [m["id"] for m in json.load(sys.stdin)["data"]])' 2>/dev/null || true
}

skilltree_vllm_stop() {
    local p
    for p in "${VLLM_PIDS[@]:-}"; do
        [ -n "$p" ] && kill "$p" 2>/dev/null || true
    done
    return 0
}

skilltree_vllm_write_nodefile() {
    local served="$1" port="$2"
    mkdir -p "$SKILLTREE_DIR/runs/vllm"
    echo "$(hostname):$port" > "$SKILLTREE_DIR/runs/vllm/${served}.node"
    echo "  node file: $SKILLTREE_DIR/runs/vllm/${served}.node -> $(hostname):$port"
}

skilltree_vllm_read_nodefile() {
    local f="$SKILLTREE_DIR/runs/vllm/$1.node"
    [ -f "$f" ] || die "node file not found: $f (is the server job running?)"
    echo "http://$(cat "$f")/v1"
}

# Free random port in [10000, 20000) that nothing on this node is listening on.
skilltree_free_port() {
    local p
    for _ in $(seq 1 50); do
        p=$((10000 + RANDOM % 10000))
        if ! (echo > "/dev/tcp/127.0.0.1/$p") 2>/dev/null; then echo "$p"; return 0; fi
    done
    echo $((10000 + RANDOM % 10000))
}

# Ensure <provider>.models[<served>] exists in an opencode.json (idempotent).
# opencode sends max_tokens ≈ the model's `output` limit, and vLLM counts that against
# --max-model-len *before* running: a 32768-token window with output=32768 rejects every
# request whose prompt exceeds ~768 tokens with
#   400 "you requested 32000 output tokens and your prompt contains at least 769 input
#        tokens, for a total of at least 32769 tokens"
# which is exactly how the Qwen3.5-9B seal-hard run failed on every call. Default the
# entry to the served window (output = a quarter of it, leaving room for the prompt).
skilltree_ensure_opencode_model() {
    local json="$1" served="$2" provider="${3:-vllm-local}"
    local win="${VLLM_SERVED_MAX_LEN:-${VLLM_MAX_MODEL_LEN:-32768}}"
    local ctx="${4:-$win}" out="${5:-$(( win / 4 ))}"
    python3 - "$json" "$served" "$provider" "$ctx" "$out" <<'PY'
import json, sys
path, served, provider, ctx, out = sys.argv[1:6]
cfg = json.load(open(path))
prov = cfg.setdefault("provider", {}).setdefault(provider, {
    "npm": "@ai-sdk/openai-compatible",
    "name": "Local vLLM",
    "options": {"baseURL": "{env:VLLM_BASE_URL}", "apiKey": "EMPTY"},
    "models": {},
})
models = prov.setdefault("models", {})
ctx, out = int(ctx), int(out)
entry = models.get(served)
if entry is None:
    models[served] = {"name": served, "limit": {"context": ctx, "output": out}}
    action = f"added {provider}/{served}"
else:
    # An entry written for a bigger window (or the old hardcoded 131072/32768 default)
    # makes opencode request more output tokens than this server can accept.
    limit = entry.setdefault("limit", {})
    old = dict(limit)
    if int(limit.get("context") or 0) > ctx or int(limit.get("output") or 0) > out:
        limit["context"], limit["output"] = ctx, out
        action = (f"resized {provider}/{served}: context {old.get('context')}->{ctx}, "
                  f"output {old.get('output')}->{out} (served window {ctx})")
    else:
        print(f"  opencode.json: {provider}/{served} already present "
              f"(context {limit.get('context')}, output {limit.get('output')})")
        raise SystemExit(0)
json.dump(cfg, open(path, "w"), indent=2)
open(path, "a").write("\n")
print(f"  opencode.json: {action} [context {ctx}, output {out}]")
PY
}
