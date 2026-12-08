#!/bin/bash
# Create (or refresh) an isolated EvoSkill run project under evoskill-runs/<RUN_NAME>.
#
# EvoSkill keeps every program/skill as a git branch of the *project root* (the
# directory holding .evoskill/). Running several models/benchmarks in the shared
# EvoSkill repo would make them fight over branches, so each SkillTree run gets its
# own tiny project: rendered .evoskill/config.toml + task.md, symlinks back to the
# EvoSkill checkout (src/, .dataset/, .env, data_directories/), its own
# opencode.json (with the served vLLM model added) and its own git repo.
#
#   scripts/evoskill_new_run.sh <RUN_NAME> <BENCH> <MODEL> [HARNESS]
#
#   BENCH   sealqa | seal-hard | seal-hard-aligned | longseal | officeqa | officeqa-skillopt | livecodebench |
#           livemathematicianbench (lmb; closed-book: web tools denied)
#   MODEL   "<provider>/<model>" for opencode.json (vllm-local/skill-ft, openrouter/<model>, ...)
#   HARNESS opencode (default) | codex | claude
#
# Env knobs: ITERATIONS(20) FRONTIER(3) CONCURRENCY(4) NO_IMPROVEMENT(5) FAILURE_SAMPLES(3)
#            TIMEOUT_SECONDS(1200) MAX_RETRIES(3) TRAIN_RATIO VAL_RATIO (bench defaults)
#            DATASET_PATH (override the bench's CSV)  FORCE=1 (re-render an existing run)
#            SKILL_MODE=tool|inject|both|tree (how skills reach the agent; default tool)
#            SKILLTREE=<tree dir>      library for SKILL_MODE=tree (linked as <run>/.skilltree)
#            SKILLS_FROM_TREE=<tree>   copy that tree's skills (flattened) into .claude/skills,
#                                      for tool/inject baselines over the same skills
#            SKILLTREE_NAMES=none|top|all  names put in the skilltree tool description
#            SKILLTREE_EMBED_DEPTH=<x> layers 1..x reached by embedding search (default 1)
#            TOOL_OUTPUT_LIMIT=<bytes> cap each tool result before it enters the session
#            TOOL_TURN_LIMIT=<n>       max agentic steps per question (opencode agent.steps)
#            TOOL_TURN_AGENTS=build    which agents the turn limit applies to (comma list)
#            GREP_GUARD=1              refuse greps whose raw output would exhaust the
#                                      opencode server's memory (plugin guard-grep.js)
#                              (0/unset = opencode's own 50KB-per-call default only)
# Prints the absolute path of the run dir on the last line.

set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/lib/env.sh"
source "$(dirname "${BASH_SOURCE[0]}")/lib/vllm.sh"

RUN_NAME="${1:?RUN_NAME}"; BENCH="${2:?BENCH}"; MODEL="${3:?MODEL}"; HARNESS="${4:-opencode}"
RUN_DIR="$SKILLTREE_DIR/evoskill-runs/$RUN_NAME"
DS="$EVOSKILL_DIR/.dataset"

# ── Benchmark table ──────────────────────────────────────────────────────────
DATA_DIRS=""; CATCOL=""
case "$BENCH" in
    sealqa|seal-0)
        DATASET="${DATASET_PATH:-$DS/seal-0.csv}"; QCOL=question; ACOL=answer; CATCOL=topic
        SCORER=multi_tolerance; TASK=task_sealqa.md; TR=0.13; VR=0.13 ;;
    seal-hard)
        DATASET="${DATASET_PATH:-$DS/seal-hard.csv}"; QCOL=question; ACOL=answer; CATCOL=topic
        SCORER=multi_tolerance; TASK=task_sealqa.md; TR=0.13; VR=0.13 ;;
    seal-hard-aligned)
        # Carries SkillOpt's sealqa_search_split membership in a `split` column
        # (train 100 / val 54 / test 100), so EvoSkill and SkillOpt score the same
        # items. Ratios are ignored when that column is present.
        DATASET="${DATASET_PATH:-$DS/seal-hard-aligned.csv}"; QCOL=question; ACOL=answer; CATCOL=topic
        SCORER=multi_tolerance; TASK=task_sealqa.md; TR=0.13; VR=0.13 ;;
    longseal)
        DATASET="${DATASET_PATH:-$DS/longseal.csv}"; QCOL=question; ACOL=answer; CATCOL=topic
        SCORER=multi_tolerance; TASK=task_sealqa.md; TR=0.13; VR=0.13 ;;
    officeqa)
        DATASET="${DATASET_PATH:-$DS/officeqa.csv}"; QCOL=question; ACOL=answer; CATCOL=difficulty
        SCORER=multi_tolerance; TASK=task_officeqa.md; TR=0.13; VR=0.13
        DATA_DIRS="\"$EVOSKILL_DIR/data_directories/treasury_bulletins_parsed\"" ;;
    officeqa-skillopt)
        # Built by scripts/build_officeqa_dataset.py: SkillOpt's officeqa_split in a `split`
        # column, each question rendered by SkillOpt's own prompt code (oracle parsed pages,
        # candidate files, source hints), graded like SkillOpt (normalized exact match).
        DATASET="${DATASET_PATH:-$DS/officeqa-skillopt.csv}"; QCOL=question; ACOL=answer; CATCOL=category
        SCORER="${OFFICEQA_SCORER:-officeqa_em}"; TASK=task_officeqa_skillopt.md; TR=0.13; VR=0.13
        DATA_DIRS="\"$EVOSKILL_DIR/data_directories/treasury_bulletins_parsed\""
        WEB_TOOLS=0 ;;
    livemathematicianbench|lmb)
        # Built by scripts/build_lmb_dataset.py: SkillOpt's id split in a `split` column,
        # choices rendered in SkillOpt's eval order, graded by the matching mcq scorer.
        DATASET="${DATASET_PATH:-$DS/livemathematicianbench-aligned.csv}"; QCOL=question; ACOL=answer
        CATCOL=category; SCORER=mcq; TASK=task_livemathematicianbench.md; TR=0.2; VR=0.1
        WEB_TOOLS=0 ;;
    livecodebench|lcb)
        DATASET="${DATASET_PATH:-$DS/livecodebench_v6.csv}"; QCOL=formatted_question; ACOL=public_test_cases
        CATCOL=difficulty; SCORER=livecodebench; TASK=task_livecodebench.md; TR=0.05; VR=0.05 ;;
    *) die "unknown BENCH '$BENCH' (sealqa|seal-hard|seal-hard-aligned|longseal|officeqa|officeqa-skillopt|livecodebench|livemathematicianbench)" ;;
esac
[ -f "$DATASET" ] || die "dataset not found: $DATASET"
# officeqa-skillopt.csv was built on another machine and names every file by that machine's
# absolute path (/home/kuzoto/research/EvoSkill/data_directories/...). Here that path doesn't
# exist and sits outside the allowed dirs, so each read on it waited on a permission prompt
# until the eval timeout (Dec 6 jobs 7722-7729). Point those paths at this checkout's data dir,
# in a sibling copy so the source CSV stays as built.
if [ -n "${DATA_DIRS:-}" ] && grep -q "/EvoSkill/data_directories/" "$DATASET" \
   && grep -v -q -F "$EVOSKILL_DIR/data_directories/" <(grep -o "/[^ ,\"'\`()]*/EvoSkill/data_directories/" "$DATASET"); then
    LOCAL_DS="${DATASET%.csv}.local.csv"
    sed -E "s#/[^ ,\"'\`()]*/EvoSkill/data_directories/#$EVOSKILL_DIR/data_directories/#g" "$DATASET" > "$LOCAL_DS.tmp.$$" \
        && mv -f "$LOCAL_DS.tmp.$$" "$LOCAL_DS"
    echo "  dataset paths rewritten to $EVOSKILL_DIR/data_directories -> $LOCAL_DS" >&2
    DATASET="$LOCAL_DS"
fi
case "$HARNESS" in opencode|codex|claude) ;; *) die "HARNESS must be opencode|codex|claude" ;; esac

TRAIN_RATIO="${TRAIN_RATIO:-$TR}"; VAL_RATIO="${VAL_RATIO:-$VR}"
CATEGORY_LINE=""; [ -n "$CATCOL" ] && CATEGORY_LINE="category_column = \"$CATCOL\""

# ── Seed skills ──────────────────────────────────────────────────────────────
# EvoSkill's agent prompt (src/harness/opencode/options.py) instructs the model
# to invoke the `brainstorming` skill before answering, and the stock EvoSkill
# repo ships it in .claude/skills/ alongside skill-creator. A run directory that
# starts with an empty .claude/skills/ therefore makes the model call a skill
# that does not exist ("Skill \"brainstorming\" not found"), wasting a turn and
# teaching it mid-run that Skill calls fail. Seed the same starter skills here so
# a SkillTree run matches stock EvoSkill. SEED_SKILLS=0 to opt out.
seed_skills() {
    local dst="$1/.claude/skills" src="$EVOSKILL_DIR/.claude/skills" n=0
    [ "${SEED_SKILLS:-1}" = 0 ] && return 0
    [ -d "$src" ] || { echo "  no seed skills at $src" >&2; return 0; }
    mkdir -p "$dst"
    for d in "$src"/*/; do
        [ -d "$d" ] || continue
        local name; name="$(basename "$d")"
        if [ ! -e "$dst/$name" ]; then
            cp -r "$d" "$dst/$name"
            n=$((n + 1))
        fi
    done
    [ "$n" -gt 0 ] && echo "  seeded $n skill(s) into .claude/skills: $(ls "$dst" | tr '\n' ' ')" >&2
    return 0
}

# ── Flat copy of a tree's skills ─────────────────────────────────────────────
# SKILLS_FROM_TREE=<tree dir>: copy every skill in the tree, flattened, into
# .claude/skills, so the tool/inject baselines get exactly the skills that
# SKILL_MODE=tree serves (skill content held fixed across delivery modes).
seed_from_tree() {
    local dst="$1/.claude/skills" tree="${SKILLS_FROM_TREE:-}" n=0 md d
    [ -n "$tree" ] || return 0
    [ -d "$tree" ] || die "SKILLS_FROM_TREE not found: $tree"
    mkdir -p "$dst"
    while IFS= read -r md; do
        d="$(dirname "$md")"
        [ -e "$dst/$(basename "$d")" ] && continue
        cp -r "$d" "$dst/"
        n=$((n + 1))
    done < <(find "$tree" -mindepth 2 -name SKILL.md | sort)
    echo "  copied $n skill(s) from $tree into .claude/skills ($(ls "$dst" | wc -l) total)" >&2
}

# ── SkillTree tool ───────────────────────────────────────────────────────────
# SKILL_MODE=tree: link the library into the run, install the opencode custom tool
# (opencode/tool/skilltree.ts, which drives the Python package through
# `python -m skilltree.server`), and render the tool description the model sees.
# Any other mode removes all three, so one run dir can be evaluated both ways.
# Runs on every invocation, not only when the run dir is created.
install_skilltree() {
    local run="$1"
    if [ "${SKILL_MODE:-tool}" = tree ]; then
        [ -n "${SKILLTREE:-}" ] || die "SKILL_MODE=tree needs SKILLTREE=<tree dir>"
        [ -d "$SKILLTREE" ] || die "skill tree not found: $SKILLTREE"
        [ -x "$SKILLTREE_DIR/.venv/bin/skilltree" ] || die "no SkillTree venv: run 'uv sync' in $SKILLTREE_DIR"
        ln -sfn "$(cd "$SKILLTREE" && pwd)" "$run/.skilltree"
        mkdir -p "$run/.opencode/tool"
        cp -f "$SKILLTREE_DIR/opencode/tool/skilltree.ts" "$run/.opencode/tool/skilltree.ts"
        "$SKILLTREE_DIR/.venv/bin/skilltree" describe "$run/.skilltree" \
            --names "${SKILLTREE_NAMES:-none}" --embed-depth "${SKILLTREE_EMBED_DEPTH:-1}" \
            $([ "${SKILLTREE_EXAMPLES:-0}" = 1 ] && echo --examples) \
            > "$run/.opencode/skilltree-description.txt"
        echo "  skilltree tool installed: $SKILLTREE (names=${SKILLTREE_NAMES:-none}, embed depth ${SKILLTREE_EMBED_DEPTH:-1}, examples ${SKILLTREE_EXAMPLES:-0})" >&2
    else
        rm -f "$run/.skilltree" "$run/.opencode/tool/skilltree.ts" "$run/.opencode/skilltree-description.txt" 2>/dev/null || true
    fi
}

if [ -d "$RUN_DIR/.evoskill" ] && [ "${FORCE:-0}" != 1 ]; then
    echo "run dir exists, keeping config: $RUN_DIR (FORCE=1 to re-render)" >&2
    # Still make sure the vllm model entry is present (served name may be new).
    case "$MODEL" in vllm-local/*) skilltree_ensure_opencode_model "$RUN_DIR/opencode.json" "${MODEL#vllm-local/}" >&2 ;; esac
    seed_skills "$RUN_DIR"
    seed_from_tree "$RUN_DIR"
    install_skilltree "$RUN_DIR"
    echo "$RUN_DIR"; exit 0
fi

mkdir -p "$RUN_DIR/.evoskill"/{data,skills,frontier,reports,logs,prompts} "$RUN_DIR/scripts"

# ── Render config.toml ───────────────────────────────────────────────────────
python3 - "$SKILLTREE_DIR/configs/evoskill/config.toml.tmpl" "$RUN_DIR/.evoskill/config.toml" <<PY
import sys
src, dst = sys.argv[1:3]
subs = {
    "@HARNESS@": "$HARNESS", "@MODEL@": "$MODEL", "@DATA_DIRS@": '''$DATA_DIRS''',
    "@TIMEOUT@": "${TIMEOUT_SECONDS:-1200}", "@RETRIES@": "${MAX_RETRIES:-3}",
    "@ITERATIONS@": "${ITERATIONS:-20}", "@FRONTIER@": "${FRONTIER:-3}",
    "@CONCURRENCY@": "${CONCURRENCY:-4}", "@NO_IMPROVEMENT@": "${NO_IMPROVEMENT:-5}",
    "@FAILURE_SAMPLES@": "${FAILURE_SAMPLES:-3}", "@DATASET_PATH@": "$DATASET",
    "@SKILL_MODE@": "${SKILL_MODE:-tool}",
    "@QCOL@": "$QCOL", "@ACOL@": "$ACOL", "@CATEGORY_LINE@": '''$CATEGORY_LINE''',
    "@TRAIN_RATIO@": "$TRAIN_RATIO", "@VAL_RATIO@": "$VAL_RATIO", "@SCORER@": "$SCORER",
}
text = open(src).read()
for k, v in subs.items():
    text = text.replace(k, v)
open(dst, "w").write(text)
PY
cp "$SKILLTREE_DIR/configs/evoskill/$TASK" "$RUN_DIR/.evoskill/task.md"
[ -f "$RUN_DIR/.evoskill/state.json" ] || echo '{"original_branch": "main"}' > "$RUN_DIR/.evoskill/state.json"

# ── Links back to the EvoSkill checkout ──────────────────────────────────────
ln -sfn "$EVOSKILL_DIR/src" "$RUN_DIR/src"                     # runner reads src/agent_profiles/base_agent/prompt.txt
ln -sfn "$EVOSKILL_DIR/.dataset" "$RUN_DIR/.dataset"
ln -sfn "$EVOSKILL_DIR/.env" "$RUN_DIR/.env"
[ -d "$EVOSKILL_DIR/data_directories" ] && ln -sfn "$EVOSKILL_DIR/data_directories" "$RUN_DIR/data_directories"
[ "${WEB_TOOLS:-1}" != 0 ] && [ -f "$EVOSKILL_DIR/scripts/websearch.py" ] && cp -f "$EVOSKILL_DIR/scripts/websearch.py" "$RUN_DIR/scripts/websearch.py"

# ── opencode.json (own copy; add the served vLLM model if needed) ────────────
[ -f "$RUN_DIR/opencode.json" ] || cp "$EVOSKILL_DIR/opencode.json" "$RUN_DIR/opencode.json"
case "$MODEL" in vllm-local/*) skilltree_ensure_opencode_model "$RUN_DIR/opencode.json" "${MODEL#vllm-local/}" >&2 ;; esac
# ── Tool-output truncation ───────────────────────────────────────────────────
# opencode caps each tool result at 2000 lines / 50KB (src/tool/truncate.ts), but that
# is per call: long rollouts still accumulate past the model's context window (OfficeQA
# hit ARC's 131k limit after ~530 greps + 299 reads). A lower per-call cap keeps the
# session inside the window, the way SkillOpt's officeqa env does (_MAX_READ_CHARS=4000).
# The plugin reads EVOSKILL_TOOL_OUTPUT_LIMIT at runtime, so the value is a job knob.
if [ -n "${TOOL_OUTPUT_LIMIT:-}" ] && [ "${TOOL_OUTPUT_LIMIT:-0}" != 0 ]; then
    mkdir -p "$RUN_DIR/.opencode/plugin"
    cp -f "$SKILLTREE_DIR/configs/evoskill/plugin/truncate-tool-output.js" \
          "$RUN_DIR/.opencode/plugin/truncate-tool-output.js"
    echo "  tool-output truncation plugin installed (limit ${TOOL_OUTPUT_LIMIT} bytes/call)" >&2
else
    rm -f "$RUN_DIR/.opencode/plugin/truncate-tool-output.js" 2>/dev/null || true
fi

# ── Grep guard ───────────────────────────────────────────────────────────────
# opencode's grep buffers ripgrep's whole output before keeping 100 matches, so one
# match-everything pattern ("| 1984 |" on OfficeQA: 4.7M lines) took the server to 7GB
# and hung it. The plugin counts the same ripgrep output first (streaming, nothing kept)
# and refuses only calls over EVOSKILL_GREP_MAX_LINES / _MAX_BYTES; others run unchanged.
if [ "${GREP_GUARD:-0}" = 1 ]; then
    mkdir -p "$RUN_DIR/.opencode/plugin"
    cp -f "$SKILLTREE_DIR/configs/evoskill/plugin/guard-grep.js" "$RUN_DIR/.opencode/plugin/guard-grep.js"
    echo "  grep guard plugin installed" >&2
else
    rm -f "$RUN_DIR/.opencode/plugin/guard-grep.js" 2>/dev/null || true
fi

# ── Tool-turn budget ─────────────────────────────────────────────────────────
# opencode's agent.steps caps agentic iterations per question: on the last step tools
# are disabled and the model must answer with text only, so a runaway question ends with
# an answer instead of burning the eval timeout. SkillOpt's officeqa env does the same
# with max_tool_turns=24 (configs/officeqa/default.yaml), which is why its sessions stay
# bounded. Applies to the primary `build` agent EvoSkill drives; add subagents
# (explore, general) via TOOL_TURN_AGENTS if task fan-out also needs bounding.
if [ -n "${TOOL_TURN_LIMIT:-}" ] && [ "${TOOL_TURN_LIMIT:-0}" != 0 ]; then
    python3 - "$RUN_DIR/opencode.json" "$TOOL_TURN_LIMIT" "${TOOL_TURN_AGENTS:-build}" <<'PY'
import json, sys
path, limit, agents = sys.argv[1], int(sys.argv[2]), sys.argv[3]
cfg = json.load(open(path))
block = cfg.setdefault("agent", {})
for name in (a.strip() for a in agents.split(",") if a.strip()):
    block.setdefault(name, {})["steps"] = limit
json.dump(cfg, open(path, "w"), indent=2)
PY
    echo "  tool-turn limit ${TOOL_TURN_LIMIT} steps for agent(s): ${TOOL_TURN_AGENTS:-build}" >&2
else
    python3 - "$RUN_DIR/opencode.json" <<'PY'
import json, sys
path = sys.argv[1]
cfg = json.load(open(path))
for name, agent in list((cfg.get("agent") or {}).items()):
    agent.pop("steps", None)
    if not agent:
        cfg["agent"].pop(name)
if not cfg.get("agent"):
    cfg.pop("agent", None)
json.dump(cfg, open(path, "w"), indent=2)
PY
fi

if [ "${WEB_TOOLS:-1}" = 0 ]; then
    # closed-book benchmark: deny the web tools outright, not just omit the prompt hint
    python3 - "$RUN_DIR/opencode.json" <<'PY'
import json, sys
path = sys.argv[1]
cfg = json.load(open(path))
cfg.setdefault("permission", {}).update({"websearch": "deny", "webfetch": "deny"})
json.dump(cfg, open(path, "w"), indent=2)
PY
    echo "  web tools denied in opencode.json (closed-book bench)" >&2
fi

# ── git repo (ProgramManager stores programs as branches here) ───────────────
# Programs/skills live in .claude/ and are committed by EvoSkill's ProgramManager
# (git branches program/<name>). Everything else stays untracked — like the
# EvoSkill repo itself keeps .evoskill/ untracked — so re-rendering config.toml
# (FORCE=1, e.g. to eval a run's skills with a different model) never conflicts
# with branch checkouts.
cat > "$RUN_DIR/.gitignore" <<'EOF'
.env
.dataset
src
data_directories
.evoskill/
__pycache__/
.skilltree
.opencode/tool/
.opencode/skilltree-description.txt
EOF
seed_skills "$RUN_DIR"
seed_from_tree "$RUN_DIR"
install_skilltree "$RUN_DIR"

if [ ! -d "$RUN_DIR/.git" ]; then
    git -C "$RUN_DIR" init -q -b main
    git -C "$RUN_DIR" -c user.name=skilltree -c user.email=skilltree@local add -A
    git -C "$RUN_DIR" -c user.name=skilltree -c user.email=skilltree@local commit -qm "init evoskill run $RUN_NAME ($BENCH, $MODEL, $HARNESS)"
fi

{
    echo "created EvoSkill run project:"
    kv Run "$RUN_NAME"
    kv Bench "$BENCH  ($SCORER scorer, q=$QCOL, a=$ACOL${CATCOL:+, cat=$CATCOL})"
    kv Dataset "$DATASET"
    kv Model "$MODEL  via $HARNESS"
    kv Config "$RUN_DIR/.evoskill/config.toml"
} >&2
echo "$RUN_DIR"
