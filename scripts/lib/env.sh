#!/bin/bash
# Shared environment helpers for SkillTree sbatch scripts. Source this file:
#   source "$(dirname "${BASH_SOURCE[0]}")/lib/env.sh"
#
# Provides:
#   SKILLTREE_DIR / EVOSKILL_DIR / SKILLOPT_DIR   repo locations (env-overridable)
#   skilltree_load_env      source SkillTree/.env then EvoSkill/.env (never overrides
#                         variables already set in the environment)
#   skilltree_setup_paths   PATH / PYTHON env, HF cache, per-job scratch cache
#   skilltree_banner TITLE  print a boxed header
#   kv KEY VALUE          aligned key/value line for banners
#   die MSG               print to stderr and exit 1
#   require_env VAR...    die if any variable is unset/empty
#   skilltree_arc_check     verify the ARC LLM API is reachable with the configured key

SKILLTREE_DIR="${SKILLTREE_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
EVOSKILL_DIR="${EVOSKILL_DIR:-$SKILLTREE_DIR/external/EvoSkill}"
SKILLOPT_DIR="${SKILLOPT_DIR:-$HOME/research/SkillOpt}"
export SKILLTREE_DIR EVOSKILL_DIR SKILLOPT_DIR

die() { echo "ERROR: $*" >&2; exit 1; }

kv() { printf '  %-16s %s\n' "$1:" "$2"; }

skilltree_banner() {
    echo "============================================="
    echo "  $*"
    echo "============================================="
}

require_env() {
    local v
    for v in "$@"; do
        [ -n "${!v:-}" ] || die "$v is not set"
    done
}

# Source .env files without clobbering values already exported by the caller.
# Hand-rolled rather than `set -a; source` so that a variable already present in
# the environment always wins. Mirrors the shell's own unquoting: strips an
# `export ` prefix, trailing CR (CRLF files), surrounding matching quotes, and
# whitespace around the key — otherwise a quoted value like KEY="sk-abc" would be
# exported with the quotes as part of the secret.
_source_env_keep() {
    local file="$1" line key val
    [ -f "$file" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"                       # CRLF
        line="${line#"${line%%[![:space:]]*}"}"    # leading whitespace
        line="${line#export }"
        case "$line" in ''|'#'*) continue ;; esac
        case "$line" in *=*) ;; *) continue ;; esac
        key="${line%%=*}"; val="${line#*=}"
        key="${key//[[:space:]]/}"
        [[ "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || continue
        val="${val%"${val##*[![:space:]]}"}"       # trailing whitespace
        # strip one layer of matching surrounding quotes
        if [ ${#val} -ge 2 ]; then
            case "$val" in
                \"*\") val="${val#\"}"; val="${val%\"}" ;;
                \'*\') val="${val#\'}"; val="${val%\'}" ;;
            esac
        fi
        [ -z "${!key:-}" ] && export "$key=$val"
    done < "$file"
    return 0
}

skilltree_load_env() {
    _source_env_keep "$SKILLTREE_DIR/.env"
    _source_env_keep "$EVOSKILL_DIR/.env"
    _source_env_keep "$SKILLOPT_DIR/.env"
    export ARC_LLM_BASE_URL="${ARC_LLM_BASE_URL:-https://llm-api.arc.vt.edu/api/v1}"
}

skilltree_setup_paths() {
    export PATH="$HOME/.local/bin:$HOME/.npm-global/bin:$HOME/.opencode/bin:$PATH"
    export PYTHONUNBUFFERED=1
    export HF_HOME="${HF_HOME:-/projects/llms-lab/hub}"
    # Avoid "nested session" errors when a harness spawns Claude/Codex SDK agents.
    unset CLAUDECODE

    local job="${SLURM_JOB_ID:-local_$$}"
    JOB_CACHE="${JOB_CACHE:-/tmp/$USER/job_${job}}"
    mkdir -p "$JOB_CACHE/torch_compile_cache" "$JOB_CACHE/torch_inductor"
    export JOB_CACHE
    export XDG_CACHE_HOME="$JOB_CACHE"
    export TORCH_HOME="$JOB_CACHE/torch"
    export TORCHINDUCTOR_CACHE_DIR="$JOB_CACHE/torch_inductor"
}

skilltree_cleanup_cache() {
    [ -n "${JOB_CACHE:-}" ] && [ -d "$JOB_CACHE" ] && rm -rf "$JOB_CACHE"
    return 0
}

skilltree_arc_check() {
    local key_env="${1:-ARC_LLM_API_KEY}"
    require_env "$key_env"
    if curl -sf --max-time 20 "$ARC_LLM_BASE_URL/models" \
        -H "Authorization: Bearer ${!key_env}" > /dev/null; then
        echo "  ARC LLM API reachable ($ARC_LLM_BASE_URL)"
    else
        die "ARC LLM API unreachable at $ARC_LLM_BASE_URL (key from \$$key_env)"
    fi
}

# Short, filesystem-safe tag for a model path or provider/model string.
#   /common/data/models/openai--gpt-oss-120b -> gpt-oss-120b
#   arc/gpt-oss-120b                          -> gpt-oss-120b
#   openrouter/openai/gpt-oss-120b            -> gpt-oss-120b
skilltree_model_tag() {
    local m="$1"
    m="${m##*/}"
    m="${m##*--}"
    m="${m//[^A-Za-z0-9._-]/_}"
    echo "$m"
}
