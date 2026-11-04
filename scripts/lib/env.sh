#!/bin/bash
# Shared environment helpers for SkillTree sbatch scripts. Source this file:
#   source "$(dirname "${BASH_SOURCE[0]}")/lib/env.sh"
#
# Provides:
#   SKILLTREE_DIR / EVOSKILL_DIR / SKILLOPT_DIR   repo locations (env-overridable)
#   SKILLFT_SCRATCH / SKILLFT_TURBO             the two storage tiers (see below)
#   SKILLFT_OUT / SKILLFT_MODELS / SKILLFT_CONTAINERS / HF_HOME  derived data dirs
#   skilltree_load_env      source SkillTree/.env then EvoSkill/.env (never overrides
#                         variables already set in the environment)
#   skilltree_setup_paths   PATH / PYTHON env, HF cache, per-job scratch cache
#   skilltree_require_turbo die unless the Turbo mount is visible (i.e. in a job)
#   skilltree_resolve_adapter PATH  rebase a legacy models/... path onto Turbo
#   skilltree_banner TITLE  print a boxed header
#   kv KEY VALUE          aligned key/value line for banners
#   die MSG               print to stderr and exit 1
#   require_env VAR...    die if any variable is unset/empty
#   skilltree_arc_check     verify the ARC LLM API is reachable with the configured key
#                         (no-op when SKILLFT_SKIP_ARC_CHECK=1)
#
# Per-machine values live in ~/.skillft-site.sh (override with $SKILLFT_SITE),
# which this file sources. Everything there uses ${VAR:-default}, so a value
# already exported by the caller always wins.

die() { echo "ERROR: $*" >&2; exit 1; }

# Derive the repo root from this file's own location before sourcing the site
# file, so a second checkout is found by where it is rather than by what the
# site file happens to name.
SKILLTREE_DIR="${SKILLTREE_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
export SKILLTREE_DIR

SKILLFT_SITE="${SKILLFT_SITE:-$HOME/.skillft-site.sh}"
# shellcheck source=/dev/null
[ -f "$SKILLFT_SITE" ] && . "$SKILLFT_SITE"

# Two storage tiers. Which one a path belongs on is decided by who has to read
# it, not by how big it is:
#   SKILLFT_SCRATCH  visible everywhere, including the login node. Repos, venvs,
#                    eval results, configs, corpora — anything you inspect by hand.
#   SKILLFT_TURBO    large and ours, but mounted ONLY INSIDE SLURM JOBS. HF weight
#                    cache, Apptainer images, training checkpoints.
# On Frances that is /z/calvo and /coe-poesia/calvo. The fallbacks below keep a
# machine with no site file working by putting everything under $HOME.
SKILLFT_SCRATCH="${SKILLFT_SCRATCH:-$HOME}"
SKILLFT_TURBO="${SKILLFT_TURBO:-$SKILLFT_SCRATCH}"
# SkillTree needs the EvoSkill submodule (it carries skill_mode=tree). The site
# file exports EVOSKILL_DIR pointing at the stand-alone EvoSkill checkout, which
# has no tree mode, so it is deliberately NOT honoured here. Use
# SKILLTREE_EVOSKILL_DIR to point at a different tree-capable checkout.
EVOSKILL_DIR="${SKILLTREE_EVOSKILL_DIR:-$SKILLTREE_DIR/external/EvoSkill}"
SKILLOPT_DIR="${SKILLOPT_DIR:-$SKILLFT_SCRATCH/research/SkillOpt}"

# Derived data locations. Scripts use these instead of $SKILLTREE_DIR/<name>, so
# moving a tier means editing one line of the site file.
SKILLFT_OUT="${SKILLFT_OUT:-$SKILLFT_SCRATCH/skillft}"
SKILLFT_MODELS="${SKILLFT_MODELS:-$SKILLFT_TURBO/skillft/models}"
SKILLFT_CONTAINERS="${SKILLFT_CONTAINERS:-$SKILLFT_TURBO/containers}"
export SKILLFT_SCRATCH SKILLFT_TURBO EVOSKILL_DIR SKILLOPT_DIR
export SKILLFT_OUT SKILLFT_MODELS SKILLFT_CONTAINERS

# First component of the Turbo path: the mount point whose presence tells us
# whether we are inside a job. /coe-poesia/calvo -> /coe-poesia
skilltree_turbo_root() {
    local p="${SKILLFT_TURBO#/}"
    echo "/${p%%/*}"
}

# Turbo is mounted on the compute nodes only — CSE will not mount it on the login
# node because the I/O there can exhaust its memory. Say that, rather than
# letting the caller hit EACCES from mkdir on an unwritable /.
skilltree_require_turbo() {
    local root; root="$(skilltree_turbo_root)"
    [ -d "$root" ] && return 0
    die "Turbo ($root) is not mounted here.
  It exists only inside Slurm jobs, never on the login node, so submit this
  instead of running it directly:
      sbatch scripts/<this-script>.sh      # or wrap the command in srun
  To work without Turbo at all, point SKILLFT_TURBO at a path that exists."
}

# Rebase a legacy in-repo "models/<run>/adapter" path onto $SKILLFT_MODELS, which
# now lives on the bulk tier, so the command lines in the script headers keep
# working. $SKILLFT_MODELS wins whenever the rebased path exists: a leftover copy
# under the repo is a fallback, not the canonical location, and preferring it
# would silently keep serving stale adapters after the move. Absolute paths pass
# through untouched.
skilltree_resolve_adapter() {
    local p="${1:-}" rebased
    [ -n "$p" ] || return 0
    case "$p" in
        /*) echo "$p"; return 0 ;;
        models/*)
            rebased="$SKILLFT_MODELS/${p#models/}"
            [ -e "$rebased" ] && { echo "$rebased"; return 0; }
            ;;
    esac
    echo "$p"
}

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
    export HF_HOME="${HF_HOME:-$SKILLFT_TURBO/hf}"
    export HUGGINGFACE_HUB_CACHE="${HUGGINGFACE_HUB_CACHE:-$HF_HOME/hub}"
    # If the HF cache is on Turbo, this script cannot run outside a job at all.
    local troot; troot="$(skilltree_turbo_root)"
    [ "${HF_HOME#"$troot"/}" != "$HF_HOME" ] && skilltree_require_turbo
    mkdir -p "$HF_HOME" "$SKILLFT_OUT"
    # Avoid "nested session" errors when a harness spawns Claude/Codex SDK agents.
    unset CLAUDECODE

    local job="${SLURM_JOB_ID:-local_$$}"
    JOB_CACHE="${JOB_CACHE:-/tmp/$USER/job_${job}}"
    mkdir -p "$JOB_CACHE/torch_compile_cache" "$JOB_CACHE/torch_inductor" "$JOB_CACHE/vllm"
    export JOB_CACHE
    export XDG_CACHE_HOME="$JOB_CACHE"
    export TORCH_HOME="$JOB_CACHE/torch"
    export TORCHINDUCTOR_CACHE_DIR="$JOB_CACHE/torch_inductor"
    # vLLM's own cache root (compile cache, etc). Setting it is what keeps the
    # cache on node-local disk; the alternative — binding over
    # $HOME/.cache/vllm inside the container — needs that destination to already
    # exist in a read-only squashfs image, and fails the mount when it does not.
    export VLLM_CACHE_ROOT="$JOB_CACHE/vllm"
}

skilltree_cleanup_cache() {
    [ -n "${JOB_CACHE:-}" ] && [ -d "$JOB_CACHE" ] && rm -rf "$JOB_CACHE"
    return 0
}

skilltree_arc_check() {
    local key_env="${1:-ARC_LLM_API_KEY}"
    # VT's endpoint needs the VT VPN and does not answer from U-M. Off-site runs
    # set this and drive the models through another provider instead.
    if [ "${SKILLFT_SKIP_ARC_CHECK:-0}" = 1 ]; then
        echo "  ARC LLM API check skipped (SKILLFT_SKIP_ARC_CHECK=1)"
        return 0
    fi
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
