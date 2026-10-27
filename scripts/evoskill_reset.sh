#!/bin/bash
# Run `evoskill reset` against a SkillTree run directory (or the EvoSkill repo).
#
# EvoSkill stores each program as a git branch (program/*) and frontier members
# as tags (frontier/*). A run that crashed mid-iteration leaves those behind, and
# the next run in the same directory dies on `git checkout -b program/iter-…`
# with exit 128. `evoskill reset` deletes those branches/tags and the loop
# checkpoint, returning the directory to a clean slate.
#
#   scripts/evoskill_reset.sh --list                 what exists, and its branches/tags
#   scripts/evoskill_reset.sh <RUN_NAME>             reset one run dir
#   scripts/evoskill_reset.sh --path <DIR>           reset an arbitrary project dir
#   scripts/evoskill_reset.sh --evoskill             reset the EvoSkill repo itself
#   scripts/evoskill_reset.sh --all                  reset every run dir under evoskill-runs/
#   scripts/evoskill_reset.sh <RUN_NAME> --dry-run   show what would be deleted
#
# `evoskill reset` only removes program branches, frontier tags and loop state —
# it does NOT touch results/, traces, logs or the run's config.toml, so a reset
# run can be started again immediately.
#
# Env: KEEP_CONFIRM=1 to be prompted per directory (default: --yes, non-interactive).

set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/env.sh"

RUNS_DIR="$SKILLTREE_DIR/evoskill-runs"
EVOSKILL_BIN="$EVOSKILL_DIR/.venv/bin/evoskill"
DRY=0; TARGETS=(); MODE=""

while [ $# -gt 0 ]; do
    case "$1" in
        --list) MODE=list ;;
        --all) MODE=all ;;
        --evoskill) TARGETS+=("$EVOSKILL_DIR") ;;
        --path) shift; TARGETS+=("${1:?--path needs a directory}") ;;
        --dry-run|-n) DRY=1 ;;
        -h|--help) sed -n '2,25p' "${BASH_SOURCE[0]}"; exit 0 ;;
        -*) die "unknown flag $1" ;;
        *) TARGETS+=("$RUNS_DIR/$1") ;;
    esac
    shift
done

[ -x "$EVOSKILL_BIN" ] || die "evoskill not found at $EVOSKILL_BIN (is the EvoSkill venv set up?)"

# Print the program branches / frontier tags a project dir currently holds.
show_state() {
    local d="$1" branches tags
    if [ ! -d "$d/.git" ]; then echo "      (not a git repo — nothing for EvoSkill to reset)"; return; fi
    branches="$(git -C "$d" for-each-ref --format='%(refname:short)' refs/heads/program 2>/dev/null | tr '\n' ' ')"
    tags="$(git -C "$d" for-each-ref --format='%(refname:short)' refs/tags/frontier 2>/dev/null | tr '\n' ' ')"
    echo "      branch:   $(git -C "$d" rev-parse --abbrev-ref HEAD 2>/dev/null)"
    echo "      programs: ${branches:-<none>}"
    echo "      frontier: ${tags:-<none>}"
}

if [ "$MODE" = list ] || { [ "$MODE" != all ] && [ ${#TARGETS[@]} -eq 0 ]; }; then
    skilltree_banner "EvoSkill project directories"
    echo "  $EVOSKILL_DIR  (the EvoSkill repo — reset with --evoskill)"
    show_state "$EVOSKILL_DIR"
    if [ -d "$RUNS_DIR" ]; then
        for d in "$RUNS_DIR"/*/; do
            [ -d "$d" ] || continue
            echo; echo "  $(basename "$d")"
            show_state "${d%/}"
        done
    fi
    echo
    echo "  Reset one:  scripts/evoskill_reset.sh <RUN_NAME>"
    echo "  Reset all:  scripts/evoskill_reset.sh --all"
    exit 0
fi

if [ "$MODE" = all ]; then
    [ -d "$RUNS_DIR" ] || die "no run directories at $RUNS_DIR"
    for d in "$RUNS_DIR"/*/; do [ -d "$d" ] && TARGETS+=("${d%/}"); done
    [ ${#TARGETS[@]} -gt 0 ] || die "no run directories found under $RUNS_DIR"
fi

RC=0
for target in "${TARGETS[@]}"; do
    name="$(basename "$target")"
    echo "============================================="
    echo "  reset: $name"
    echo "  path:  $target"
    if [ ! -d "$target/.evoskill" ]; then
        echo "  SKIP — no .evoskill/ here (not an EvoSkill project)"; RC=1; continue
    fi
    show_state "$target"
    if [ "$DRY" = 1 ]; then
        echo "  (dry run — nothing deleted)"; echo; continue
    fi
    # reset resolves the project from the CWD, so run it from inside the target.
    args=(reset); [ "${KEEP_CONFIRM:-0}" = 1 ] || args+=(--yes)
    if (cd "$target" && "$EVOSKILL_BIN" "${args[@]}"); then
        echo "  -> after reset:"; show_state "$target"
    else
        echo "  FAILED to reset $name"; RC=1
    fi
    echo
done
exit $RC
