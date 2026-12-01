#!/bin/bash
#SBATCH --job-name=skilltree-evoskill
#SBATCH --time=12:00:00
#SBATCH --cpus-per-task=8
#SBATCH --mem=16G
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --output=job-outputs/evoskill/evoskill-%j.out
#SBATCH --error=job-outputs/evoskill/evoskill-%j.err
# No --account / --partition here: sbatch reads SBATCH_ACCOUNT / SBATCH_PARTITION from
# the environment (~/.skillft-site.sh), and scripts/submit.sh passes them explicitly.

# Run / evaluate EvoSkill on a benchmark with a model that is either
#   (a) served by vLLM inside this job            -> set VLLM_MODEL
#   (b) served by a running sbatch_vllm_server.sh -> set VLLM_SERVED (reads runs/vllm/<served>.node)
#   (c) a paid API provider (OpenRouter / Together / ...) -> set MODEL="<provider>/<model>"
# (a) and (b) are the defaults we use: they cost nothing. Nothing here falls back to (c).
#
# Submit through scripts/submit.sh (it sizes the allocation from VLLM_MODEL/VLLM_GPUS):
#
#   # Qwen3.5-9B + SkillFT LoRA, tree mode on SealQA (1 GPU, in-job vLLM)
#   BENCH=sealqa MODE=eval-baseline-test SKILL_VAL_RATIO=0.3 SEED_SKILLS=0 \
#   SKILL_MODE=tree SKILLTREE=trees/test-v1 \
#   VLLM_MODEL=Qwen/Qwen3.5-9B VLLM_GPUS=1 VLLM_MAX_MODEL_LEN=65536 \
#   LORA_ADAPTER=models/qwen3.5-9b-skill-v2-assistant-16k/adapter LORA_NAME=skill-ft-16k \
#   RUN_NAME=ft16k_sealqa_tree scripts/submit.sh evoskill
#
#   # EvoSkill loop with gpt-oss-120b (4 GPUs = the whole per-user cap), then organize
#   # its best skills into trees/<RUN_NAME> with the same served model
#   BENCH=sealqa MODE=run VLLM_MODEL=openai/gpt-oss-120b VLLM_GPUS=4 ORGANIZE=1 \
#   RUN_NAME=gpt-oss-120b_sealqa_v1 scripts/submit.sh evoskill
#
#   # CPU-only client of a server started with `scripts/submit.sh vllm Qwen/Qwen3.5-9B qwen3.5-9b`
#   BENCH=sealqa MODE=eval-baseline-test VLLM_SERVED=qwen3.5-9b scripts/submit.sh evoskill
#
# Env:
#   BENCH        sealqa | seal-hard | seal-hard-aligned | longseal | officeqa | livecodebench |
#                officeqa-skillopt (SkillOpt's split + oracle pages, exact-match scorer)
#                livemathematicianbench (lmb; closed-book, web tools denied)  (required)
#                seal-hard-aligned uses SkillOpt's sealqa_search split, for like-for-like comparison
#   MODE         run | eval | eval-test | eval-baseline | eval-baseline-test        (default: run)
#   MODEL        "<provider>/<model>" (required unless VLLM_MODEL / VLLM_SERVED given)
#   HARNESS      opencode (default) | codex | claude   [codex/claude + vLLM need extra wiring, see README]
#   RUN_NAME     evoskill-runs/<RUN_NAME> project (default: <model-tag>_<bench>_v1)
#   VLLM_MODEL   model path / HF id to serve in-job;  SERVED_NAME (default: model tag)
#   LORA_ADAPTER LoRA dir served as LORA_NAME (default skill-ft) — the agent then uses vllm-local/<LORA_NAME>
#   VLLM_TP (default #GPUs)  VLLM_MAX_MODEL_LEN (32768)  VLLM_PORT (random)  TOOL_PARSER / REASONING_PARSER
#   VLLM_SERVED  served name of an external server started by sbatch_vllm_server.sh
#   VLLM_BASE_URL explicit external endpoint (http://host:port/v1); implies MODEL=vllm-local/<VLLM_SERVED>
#   ITERATIONS CONCURRENCY TRAIN_RATIO VAL_RATIO TIMEOUT_SECONDS MAX_RETRIES  -> config.toml (new runs only)
#   TOOL_TURN_LIMIT  max agentic steps per question (opencode `agent.steps`). On the
#                last step tools are disabled and the model must answer with text only,
#                so a runaway question returns an answer instead of hitting the 17-min
#                eval timeout. SkillOpt's officeqa env uses max_tool_turns=24.
#                TOOL_TURN_AGENTS (default build) picks which agents it applies to.
#   TOOL_OUTPUT_LIMIT  bytes per tool result before it enters the opencode session
#                (unset = opencode's own 2000-line/50KB per-call cap only). Long
#                rollouts accumulate many capped results and can still exceed the
#                model's context window: OfficeQA hit ARC's 131k limit
#                (400 "Input length (172494) exceeds model's maximum context length").
#                4000 matches SkillOpt's officeqa env (_MAX_READ_CHARS).
#   SEARCH       exa (default) | serper. opencode's built-in websearch/codesearch are
#                Exa-backed (free MCP tier) and rate-limit hard — 73-100% of searches
#                returned 429 in jobs 586140/599734/602299. SEARCH=serper leaves them
#                unregistered (EVOSKILL_EXA=0) so all search goes through
#                scripts/websearch.py (Serper + disk cache), and the agent prompt is
#                rewritten to name that path instead of a tool that does not exist.
#   SKILL_SCOPE  which skills the agent may discover: project (default) | all | none.
#                opencode also scans ~/.claude/skills and ~/.agents/skills, so Claude Code's
#                synced plugin skills (deep-research, docs, xlsx, ...) otherwise appear in
#                every run's menu — job 623576 invoked deep-research with SEED_SKILLS=0.
#                "project" points opencode's home at an empty per-job dir so only the run's
#                own .claude/skills is found; "none" disables external skill discovery
#                entirely (true no-skill control); "all" is opencode's default behaviour.
#   CONTINUE     eval modes only: rerun just the questions earlier evals of the same
#                RUN_NAME and MODE left without an answer (error, timeout, empty answer,
#                job died), reusing the answered ones. 1 = all earlier trace dirs of this
#                run; or a comma list of job ids / trace dirs. The new trace dir holds the
#                whole split and the reported accuracy covers all questions. Refused if
#                an earlier run used a different setup (see run_meta.json in each dir).
#   SKILL_VAL_RATIO  hold this fraction of the train pool out as the skill-selection set
#                (default unset = off). EvoSkill otherwise evolves against `val` and reports
#                progress on that same `val`. With e.g. 0.3 the loop selects on the carved
#                slice, `eval --test` reports the dataset's real `val`, and the dataset's
#                `test` split is not read at all — keep it for the final unset run.
#                SKILL_VAL_SEED (42) controls which items are carved.
#   DISABLE_TOOLS  comma list of opencode tools withheld from the agent
#                (default "question"). opencode's `question` tool awaits a human reply
#                with no timeout, so in a headless run it hangs until TIMEOUT_SECONDS and
#                then burns every retry — 35 of 41 timeouts in job 599734 were this.
#                Set DISABLE_TOOLS="" to restore opencode's full tool set.
#   SKILL_NUDGE=0  drop the system-prompt line that tells the model to use skills first
#                ("use the brainstorming skill" in tool mode, "use the skilltree tool" in
#                tree mode). Applies to every agent of the run (solver, proposer, ...);
#                the Skill / skilltree tools stay available. Default 1 (nudge on).
#   SKILLTREE_QUERY  tree mode: who writes the search query. model (default: the agent's
#                own `query`) | task (the harness writes it from the question, once per
#                question, SkillFlow-style) | context (from the question + the conversation
#                so far + the agent's query). Written by the base model on this job's vLLM.
#                traverse: a traverser subagent (same base model) writes the query, takes the
#                top SKILLTREE_TOP_K entry-layer matches (no cutoff), walks down by choosing,
#                and returns one skill in full (skilltree/traverser.py; SKILLTREE_TRAVERSE_STEPS
#                max choices, default 6; SKILLTREE_TRAVERSE_FLOOR optional score floor).
#                traverse-flat: control, the subagent picks from all skills in one flat list.
#   SKILLTREE_LISTING  tree mode: plain (default) | ranked — ranked listings sort entries by
#                similarity to the query, name what each category contains (skills and
#                subcategories), and, when the listing holds skills, end with the exact
#                call that loads the best-scoring one.
#   SKILLTREE_EXAMPLES=1  tree mode: append a worked search -> load example to the
#                skilltree tool description (models tend to stop at the first listing).
#   FORCE_FIRST_SKILL=1  force each question's first model turn to call the skill tool
#                (skilltree in tree mode, skill in tool mode) via scripts/force_tool_proxy.py
#                in front of vLLM; the model still writes the query / picks the skill.
#                No effect in none/inject mode (no such tool offered). Meant for evals;
#                every call is logged to results/evoskill/<RUN_NAME>/force-proxy-*.jsonl.
#   FORCE_SKILL_MAX_CALLS=N  with FORCE_FIRST_SKILL=1, tree mode: also force skilltree on
#                the turn after each listing, until a skill loads, a search finds nothing,
#                or the question has made N skilltree calls (default 1 = first turn only).
#   GREP_GUARD=1 refuse grep calls whose raw ripgrep output passes GREP_MAX_LINES
#                (default 200000) or GREP_MAX_BYTES (default 512MB). opencode buffers the
#                whole output before truncating, so a match-everything pattern hangs the
#                server (OfficeQA "| 1984 |": 4.7M lines, 7GB). Other greps run unchanged.
#   SKILL_MODE   tool (default) | inject | both | tree — how active skills reach the agent.
#                "inject" puts full skill text in the system prompt and withdraws the
#                Skill tool (SkillOpt / WikiSkill style), removing triggering as a confound.
#                EVOSKILL_SKILL_INJECT_EXCLUDE overrides which skills are left out
#                (default: skill-creator).
#                "tree" withdraws the Skill tool and gives the agent the skilltree tool
#                over SKILLTREE (eval modes only: the evolution loop writes flat skills
#                to .claude/skills, which the tree does not see).
#   SKILLTREE    tree directory for SKILL_MODE=tree (e.g. trees/test-v1)
#   SKILLS_FROM_TREE  copy a tree's skills (flattened) into the run's .claude/skills, so
#                SKILL_MODE=tool|inject baselines see exactly the skills tree mode serves
#                (use with SEED_SKILLS=0 and MODE=eval-baseline[-test]).
#   SKILLTREE_EMBED_DEPTH  layers 1..x reached only by embedding search (default 1)
#   SKILLTREE_TOP_K        entry-layer matches per query (default 1)
#   SKILLTREE_MIN_SCORE    no-match cutoff: a query whose best entry-layer cosine is below
#                this gets "no matching skill" instead of the closest category
#                (default: skilltree.navigator.DEFAULT_MIN_SCORE)
#   SKILLTREE_PICK_AFTER_LIST  1: a search right after a listing (same question) opens the
#                listed entry closest to the query instead of searching from the root
#                (skilltree/server.py). Default 0.
#   SKILLTREE_NAMES        none (default) | top | all — node names in the tool description
#                ("all" is the name-map ablation: the model can jump to leaves by name)
#   SKILLTREE_EMBED_MODEL  sentence-transformers model (default BAAI/bge-base-en-v1.5)
#   ORGANIZE=1   after a successful MODE=run, build a skill tree from the run's best
#                program with `skilltree organize` into ORGANIZE_OUT (default
#                trees/<RUN_NAME>). ORGANIZE_ARGS is appended (e.g. "--max-children 4").
#                The organizer names categories with the SAME vLLM-served model the run
#                used (it runs before the in-job server is stopped). Set ORGANIZER_MODEL
#                to another model on that server (e.g. the base SERVED_NAME instead of
#                the LoRA), or ORGANIZER_BASE_URL (+ ORGANIZER_API_KEY) for a different
#                endpoint. A run on a paid API skips organizing unless ORGANIZER_BASE_URL
#                is set — the organizer never calls a paid API by default.
#   EXTRA_ARGS   appended to the evoskill command (e.g. "--verbose", "--continue", "--quiet")
#   LCB_SANDBOX_BACKEND  livecodebench code executor (default: subprocess — no Docker in jobs)
#   EVOSKILL_DEBUG_DIR   optional harness debug dump dir
#
# Outputs: results/evoskill/<RUN_NAME>/<mode>-<jobid>.log (+ report .md copied from .evoskill/reports)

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

BENCH="${BENCH:?set BENCH (sealqa|seal-hard|seal-hard-aligned|longseal|officeqa|officeqa-skillopt|livecodebench|livemathematicianbench)}"
MODE="${MODE:-run}"
HARNESS="${HARNESS:-opencode}"
MODEL="${MODEL:-}"
VLLM_MODEL="${VLLM_MODEL:-}"
VLLM_SERVED="${VLLM_SERVED:-}"
VLLM_BASE_URL="${VLLM_BASE_URL:-}"
LORA_ADAPTER="${LORA_ADAPTER:-}"
LORA_NAME="${LORA_NAME:-skill-ft}"
EXTRA_ARGS="${EXTRA_ARGS:-}"

mkdir -p job-outputs/evoskill
skilltree_load_env
skilltree_setup_paths

# ── Resolve the model spec ───────────────────────────────────────────────────
SERVE_IN_JOB=0
if [ -n "$VLLM_MODEL" ]; then
    SERVE_IN_JOB=1
    SERVED_NAME="${SERVED_NAME:-$(skilltree_model_tag "$VLLM_MODEL")}"
    if [ -n "$LORA_ADAPTER" ]; then
        MODEL="vllm-local/$LORA_NAME"; MODEL_TAG="$LORA_NAME"
    else
        MODEL="vllm-local/$SERVED_NAME"; MODEL_TAG="$SERVED_NAME"
    fi
elif [ -n "$VLLM_BASE_URL" ] || [ -n "$VLLM_SERVED" ]; then
    [ -n "$VLLM_SERVED" ] || die "VLLM_BASE_URL given but VLLM_SERVED (served model name) is not"
    [ -n "$VLLM_BASE_URL" ] || VLLM_BASE_URL="$(skilltree_vllm_read_nodefile "$VLLM_SERVED")"
    MODEL="vllm-local/$VLLM_SERVED"; MODEL_TAG="$VLLM_SERVED"
else
    [ -n "$MODEL" ] || die "no model: set VLLM_MODEL=<HF id or path> (serve in this job, e.g. Qwen/Qwen3.5-9B)
  or VLLM_SERVED=<name> (reuse a scripts/submit.sh vllm server). MODEL=<provider>/<model>
  selects a paid API provider and is never assumed."
    MODEL_TAG="$(skilltree_model_tag "$MODEL")"
fi
RUN_NAME="${RUN_NAME:-${MODEL_TAG}_${BENCH}_v1}"
RESULTS_DIR="$SKILLTREE_DIR/results/evoskill/$RUN_NAME"
mkdir -p "$RESULTS_DIR"

# ── evoskill command for MODE ────────────────────────────────────────────────
case "$MODE" in
    run)                 EVO_CMD=(run) ;;
    eval)                EVO_CMD=(eval) ;;
    eval-test)           EVO_CMD=(eval --test) ;;
    eval-baseline)       EVO_CMD=(eval --baseline) ;;
    eval-baseline-test)  EVO_CMD=(eval --baseline --test) ;;
    *) die "MODE must be run|eval|eval-test|eval-baseline|eval-baseline-test" ;;
esac
if [ "${SKILL_MODE:-}" = tree ] && [ "$MODE" = run ]; then
    die "SKILL_MODE=tree is eval-only (eval|eval-test|eval-baseline|eval-baseline-test)"
fi
# The env var beats the run's config.toml, so an existing run dir can be evaluated
# in another mode without FORCE=1 re-rendering it.
[ -n "${SKILL_MODE:-}" ] && export EVOSKILL_SKILL_MODE="$SKILL_MODE"

skilltree_banner "SkillTree x EvoSkill"
kv Bench "$BENCH"
kv Mode "$MODE"
kv Model "$MODEL  (harness: $HARNESS)"
[ "$SERVE_IN_JOB" = 1 ] && kv "vLLM (in-job)" "$VLLM_MODEL${LORA_ADAPTER:+ + LoRA $LORA_ADAPTER}"
[ -n "$VLLM_BASE_URL" ] && [ "$SERVE_IN_JOB" = 0 ] && kv "vLLM (extern)" "$VLLM_BASE_URL"
kv Run "$RUN_NAME"
kv "Skill mode" "${SKILL_MODE:-tool}"
kv Results "$RESULTS_DIR"
kv Node "$(hostname)  GPUs: $(nvidia-smi -L 2>/dev/null | wc -l)"
echo

# ── Provider preflight ───────────────────────────────────────────────────────
case "$MODEL" in
    arc/*|arc2/*|arc3/*) die "ARC providers (llm-api.arc.vt.edu) are unreachable from Frances; serve the model with VLLM_MODEL" ;;
    openrouter/*) require_env OPENROUTER_API_KEY ;;
    togetherai/*) require_env TOGETHER_AI_API_KEY ;;
    togetherai2/*) require_env TOGETHER_AI_API_KEY2 ;;
    vllm-local/*) ;;
    *) echo "  (no preflight for provider '${MODEL%%/*}')" ;;
esac
if [ "$HARNESS" != opencode ] && [[ "$MODEL" == vllm-local/* ]]; then
    echo "WARNING: HARNESS=$HARNESS with a vLLM model: the $HARNESS harness does not read opencode.json;" >&2
    echo "         point it at the server yourself (codex: OPENAI_BASE_URL / model_provider; claude: ANTHROPIC_BASE_URL)." >&2
fi

# ── Serve the model if requested ─────────────────────────────────────────────
cleanup() {
    echo "Cleaning up..."
    skilltree_vllm_stop
    skilltree_cleanup_cache
    [ -n "${SAMPLER_PID:-}" ] && kill "$SAMPLER_PID" 2>/dev/null
    [ -n "${FORCE_PROXY_PID:-}" ] && kill "$FORCE_PROXY_PID" 2>/dev/null
}
trap cleanup EXIT

if [ "$SERVE_IN_JOB" = 1 ]; then
    skilltree_vllm_module
    NGPU="$(nvidia-smi -L 2>/dev/null | wc -l)"
    VLLM_TP="${VLLM_TP:-${NGPU:-1}}"
    VLLM_PORT="${VLLM_PORT:-$(skilltree_free_port)}"
    skilltree_vllm_start "$VLLM_MODEL" "$SERVED_NAME" "$VLLM_PORT" "$VLLM_TP" \
        "${VLLM_MAX_MODEL_LEN:-32768}" "$LORA_ADAPTER" "$LORA_NAME"
    skilltree_vllm_wait "$VLLM_PORT" "$VLLM_LAST_PID" || exit 1
    VLLM_BASE_URL="http://localhost:${VLLM_PORT}/v1"
fi

# ── Forced first skill call (FORCE_FIRST_SKILL=1) ────────────────────────────
# opencode can't name a tool to force, so a proxy in front of vLLM rewrites the
# first chat request of each question to force the skill / skilltree tool.
if [ "${FORCE_FIRST_SKILL:-0}" = 1 ]; then
    [ -n "$VLLM_BASE_URL" ] || die "FORCE_FIRST_SKILL=1 needs a vLLM endpoint (VLLM_MODEL or VLLM_BASE_URL)"
    case "$MODE" in run) echo "WARNING: FORCE_FIRST_SKILL=1 with MODE=run also forces the loop's other agents (proposer, ...)" >&2 ;; esac
    mkdir -p "$RESULTS_DIR"
    FORCE_PORT="$(skilltree_free_port)"
    FORCE_LOG="$RESULTS_DIR/force-proxy-${MODE}-${SLURM_JOB_ID:-local}.jsonl"
    python3 "$SKILLTREE_DIR/scripts/force_tool_proxy.py" --upstream "$VLLM_BASE_URL" --port "$FORCE_PORT" \
        --log "$FORCE_LOG" --max-calls "${FORCE_SKILL_MAX_CALLS:-1}" &
    FORCE_PROXY_PID=$!
    for _ in $(seq 1 30); do
        curl -sf "http://127.0.0.1:${FORCE_PORT}/health" >/dev/null 2>&1 && break
        kill -0 "$FORCE_PROXY_PID" 2>/dev/null || die "force_tool_proxy exited at startup"
        sleep 1
    done
    curl -sf "http://127.0.0.1:${FORCE_PORT}/health" >/dev/null 2>&1 || die "force_tool_proxy not answering on port $FORCE_PORT"
    VLLM_BASE_URL="http://127.0.0.1:${FORCE_PORT}/v1"
    export EVOSKILL_FORCE_FIRST_SKILL=1 EVOSKILL_FORCE_MAX_CALLS="${FORCE_SKILL_MAX_CALLS:-1}"
    kv "Force 1st skill" "on (proxy :$FORCE_PORT; log $FORCE_LOG)"
    [ "$EVOSKILL_FORCE_MAX_CALLS" -gt 1 ] && kv "Force follow-up" "skilltree forced after each listing, up to $EVOSKILL_FORCE_MAX_CALLS calls"
else
    unset EVOSKILL_FORCE_FIRST_SKILL EVOSKILL_FORCE_MAX_CALLS
    kv "Force 1st skill" "off"
fi
[ -n "$VLLM_BASE_URL" ] && export VLLM_BASE_URL && echo "VLLM_BASE_URL=$VLLM_BASE_URL"

# ── Run project dir ──────────────────────────────────────────────────────────
RUN_DIR="$("$SKILLTREE_DIR/scripts/evoskill_new_run.sh" "$RUN_NAME" "$BENCH" "$MODEL" "$HARNESS")" || exit 1
CONFIG="$RUN_DIR/.evoskill/config.toml"
export OPENCODE_CONFIG="$RUN_DIR/opencode.json"
if [ "${SKILL_MODE:-}" = tree ]; then
    # Read by the skilltree tool inside the opencode server (and by EvoSkill's cache key).
    export SKILLTREE_PATH="$(readlink -f "$RUN_DIR/.skilltree")"
    export SKILLTREE_PYTHON="$SKILLTREE_DIR/.venv/bin/python"
    export SKILLTREE_EMBED_DEPTH="${SKILLTREE_EMBED_DEPTH:-1}" SKILLTREE_TOP_K="${SKILLTREE_TOP_K:-1}"
    export SKILLTREE_NAMES="${SKILLTREE_NAMES:-none}"
    export SKILLTREE_LOG="${SKILLTREE_LOG:-$RESULTS_DIR/skilltree-${MODE}-${SLURM_JOB_ID:-local}.jsonl}"
    kv "Skill tree" "$SKILLTREE_PATH"
    [ -n "${SKILLTREE_MIN_SCORE:-}" ] && export SKILLTREE_MIN_SCORE
    export SKILLTREE_PICK_AFTER_LIST="${SKILLTREE_PICK_AFTER_LIST:-0}"
    [ -n "${SKILLTREE_TRAVERSE_STEPS:-}" ] && export SKILLTREE_TRAVERSE_STEPS
    [ -n "${SKILLTREE_TRAVERSE_FLOOR:-}" ] && export SKILLTREE_TRAVERSE_FLOOR
    [ "$SKILLTREE_PICK_AFTER_LIST" = 1 ] && kv "Tree follow-up" "a search right after a listing opens the closest listed entry"
    export SKILLTREE_LISTING="${SKILLTREE_LISTING:-plain}"
    case "$SKILLTREE_LISTING" in
        plain) kv "Tree listing" "plain (names + descriptions)" ;;
        ranked) kv "Tree listing" "ranked (similarity scores, names inside each category, load call when skills are listed)" ;;
        *) die "SKILLTREE_LISTING must be plain|ranked, not '$SKILLTREE_LISTING'" ;;
    esac
    export SKILLTREE_EXAMPLES="${SKILLTREE_EXAMPLES:-0}"
    kv "Tree examples" "$([ "$SKILLTREE_EXAMPLES" = 1 ] && echo "on (worked search -> load example in the tool description)" || echo off)"
    # Who writes the search query: model (default) | task | context (skilltree/query_writer.py).
    # The writer is always the base model on this job's vLLM, also in LoRA runs.
    export SKILLTREE_QUERY="${SKILLTREE_QUERY:-model}"
    case "$SKILLTREE_QUERY" in
        model) kv "Tree query" "written by the agent" ;;
        task|context|traverse|traverse-flat)
            export SKILLTREE_QUERY_MODEL="${SKILLTREE_QUERY_MODEL:-${SERVED_NAME:-${VLLM_SERVED:-}}}"
            [ -n "$SKILLTREE_QUERY_MODEL" ] || die "SKILLTREE_QUERY=$SKILLTREE_QUERY needs a vLLM model (VLLM_MODEL or VLLM_SERVED)"
            case "$SKILLTREE_QUERY" in
                task|context) kv "Tree query" "written by the harness from the $([ "$SKILLTREE_QUERY" = task ] && echo task || echo "task + conversation") ($SKILLTREE_QUERY_MODEL, thinking off)" ;;
                traverse) kv "Tree selection" "traverser subagent ($SKILLTREE_QUERY_MODEL, thinking off): query -> top-$SKILLTREE_TOP_K entries -> walks down, returns one skill (max ${SKILLTREE_TRAVERSE_STEPS:-6} choices)" ;;
                traverse-flat) kv "Tree selection" "traverser subagent ($SKILLTREE_QUERY_MODEL, thinking off) picks one skill from the flat list (control)" ;;
            esac ;;
        *) die "SKILLTREE_QUERY must be model|task|context|traverse|traverse-flat, not '$SKILLTREE_QUERY'" ;;
    esac
    kv "Tree search" "embed depth $SKILLTREE_EMBED_DEPTH, top-k $SKILLTREE_TOP_K, names $SKILLTREE_NAMES, min score ${SKILLTREE_MIN_SCORE:-default}"
    kv "Tree call log" "$SKILLTREE_LOG"
fi
export LCB_SANDBOX_BACKEND="${LCB_SANDBOX_BACKEND:-subprocess}"
# Closed-book benchmarks: no web-search guidance in the agent prompt (the run's
# opencode.json also denies the tools). Override with EVOSKILL_WEB_TOOLS=1.
case "$BENCH" in
    livemathematicianbench|lmb) export EVOSKILL_WEB_TOOLS="${EVOSKILL_WEB_TOOLS:-0}" ;;
    officeqa-skillopt) export EVOSKILL_WEB_TOOLS="${EVOSKILL_WEB_TOOLS:-0}" ;;
    *) export EVOSKILL_WEB_TOOLS="${EVOSKILL_WEB_TOOLS:-1}" ;;
esac
kv "Web tools" "$([ "$EVOSKILL_WEB_TOOLS" = 0 ] && echo "denied (closed-book)" || echo allowed)"

# Per-call tool-output cap. Exported for the opencode server (the plugin installed into
# the run dir by evoskill_new_run.sh reads it at tool-execution time).
if [ -n "${TOOL_TURN_LIMIT:-}" ] && [ "${TOOL_TURN_LIMIT:-0}" != 0 ]; then
    export TOOL_TURN_LIMIT TOOL_TURN_AGENTS="${TOOL_TURN_AGENTS:-build}"
    kv "Tool turn limit" "$TOOL_TURN_LIMIT steps (agents: $TOOL_TURN_AGENTS)"
else
    kv "Tool turn limit" "none (unbounded agentic steps)"
fi

if [ -n "${TOOL_OUTPUT_LIMIT:-}" ] && [ "${TOOL_OUTPUT_LIMIT:-0}" != 0 ]; then
    export TOOL_OUTPUT_LIMIT EVOSKILL_TOOL_OUTPUT_LIMIT="$TOOL_OUTPUT_LIMIT"
    kv "Tool output cap" "$TOOL_OUTPUT_LIMIT bytes/call (truncation plugin)"
else
    kv "Tool output cap" "opencode default (2000 lines / 50KB per call)"
fi

case "${SEARCH:-exa}" in
    exa)    export EVOSKILL_EXA=1; kv "Search tools" "built-in websearch/codesearch (Exa free tier; rate-limited)" ;;
    serper) export EVOSKILL_EXA=0; kv "Search tools" "scripts/websearch.py only (Serper, cached; Exa tools unregistered)" ;;
    *) die "SEARCH must be exa|serper" ;;
esac

case "${SKILL_SCOPE:-project}" in
    project)
        OPENCODE_HOME="${JOB_CACHE:-/tmp/$USER/job_${SLURM_JOB_ID:-local}}/opencode-home"
        mkdir -p "$OPENCODE_HOME"
        export OPENCODE_TEST_HOME="$OPENCODE_HOME"
        unset OPENCODE_DISABLE_CLAUDE_CODE_SKILLS
        kv "Skill scope" "project only (global ~/.claude/skills hidden)" ;;
    none)
        export OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1
        unset OPENCODE_TEST_HOME
        kv "Skill scope" "none (external skill discovery disabled)" ;;
    all)
        unset OPENCODE_TEST_HOME OPENCODE_DISABLE_CLAUDE_CODE_SKILLS
        kv "Skill scope" "all (opencode default: project + global ~/.claude/skills)" ;;
    *) die "SKILL_SCOPE must be project|all|none" ;;
esac

if [ -n "${SKILL_VAL_RATIO:-}" ] && [ "${SKILL_VAL_RATIO:-0}" != 0 ]; then
    export EVOSKILL_SKILL_VAL_RATIO="$SKILL_VAL_RATIO" EVOSKILL_SKILL_VAL_SEED="${SKILL_VAL_SEED:-42}"
    kv "Skill-val slice" "$SKILL_VAL_RATIO of train (seed ${SKILL_VAL_SEED:-42}); progress on val, test unused"
else
    unset EVOSKILL_SKILL_VAL_RATIO
    kv "Skill-val slice" "off (evolves and reports on the dataset's val split)"
fi

DISABLE_TOOLS="${DISABLE_TOOLS-question}"
if [ -n "$DISABLE_TOOLS" ]; then
    export EVOSKILL_DISABLE_TOOLS="$DISABLE_TOOLS"
    kv "Tools withheld" "$DISABLE_TOOLS (never offered to the model)"
else
    unset EVOSKILL_DISABLE_TOOLS
    kv "Tools withheld" "none (opencode may ask the user and hang)"
fi

if [ "${SKILL_NUDGE:-1}" = 0 ]; then
    export EVOSKILL_SKILL_NUDGE=0
    kv "Skill nudge" "off (no 'use the skill/skilltree first' line in the prompt)"
else
    unset EVOSKILL_SKILL_NUDGE
    kv "Skill nudge" "on"
fi

if [ "${GREP_GUARD:-0}" = 1 ]; then
    export GREP_GUARD
    export EVOSKILL_GREP_MAX_LINES="${GREP_MAX_LINES:-200000}" EVOSKILL_GREP_MAX_BYTES="${GREP_MAX_BYTES:-536870912}"
    kv "Grep guard" "refuse > $EVOSKILL_GREP_MAX_LINES lines or $EVOSKILL_GREP_MAX_BYTES bytes (guard-grep plugin)"
else
    kv "Grep guard" "off (opencode default grep)"
fi

# Web search cache shared across every EvoSkill run (scripts/websearch.py uses
# Serper when SERPER_API_KEY is set, else DuckDuckGo). Collapses repeated
# queries and freezes results so baseline vs fine-tuned runs are graded on the
# same evidence. Set EVOSKILL_WEBSEARCH_CACHE="" to disable.
export EVOSKILL_WEBSEARCH_CACHE="${EVOSKILL_WEBSEARCH_CACHE-$SKILLTREE_DIR/cache/websearch}"
if [ -n "$EVOSKILL_WEBSEARCH_CACHE" ]; then
    mkdir -p "$EVOSKILL_WEBSEARCH_CACHE"
    kv "Search cache" "$EVOSKILL_WEBSEARCH_CACHE ($(ls "$EVOSKILL_WEBSEARCH_CACHE" | wc -l) queries warm)"
    [ -n "${SERPER_API_KEY:-}" ] && kv "Search provider" "serper (cached)" || kv "Search provider" "duckduckgo (cached; set SERPER_API_KEY for Serper)"
fi
[ -n "${EVOSKILL_DEBUG_DIR:-}" ] && export EVOSKILL_DEBUG_DIR && mkdir -p "$EVOSKILL_DEBUG_DIR"

# Per-question traces: one JSON per evaluated question (question, ground truth,
# final answer, metrics, and which tools/skills the agent invoked). Set
# EVOSKILL_TRACE_DIR="" to disable, EVOSKILL_TRACE_MESSAGES=0 to omit raw payloads.
# CONTINUE: rerun only the questions earlier evals of this RUN_NAME left without an
# answer (any reason); answered ones are reused. Resolved before this job's own trace
# dir exists, so it never picks itself up.
if [ -n "${CONTINUE:-}" ] && [ "$CONTINUE" != 0 ]; then
    case "$MODE" in eval*) ;; *) die "CONTINUE works with the eval modes only (MODE=$MODE)" ;; esac
    PREV_TRACES=()
    if [ "$CONTINUE" = 1 ]; then
        for _d in "$RESULTS_DIR/traces/${MODE}-"*/; do
            [ -d "$_d" ] && PREV_TRACES+=("${_d%/}")
        done
    else
        IFS=, read -ra _ids <<< "$CONTINUE"
        for _id in "${_ids[@]}"; do
            case "$_id" in */*) _d="$_id" ;; *) _d="$RESULTS_DIR/traces/${MODE}-$_id" ;; esac
            [ -d "$_d" ] || die "CONTINUE: no trace dir $_d"
            PREV_TRACES+=("$_d")
        done
    fi
    [ ${#PREV_TRACES[@]} -gt 0 ] || die "CONTINUE: no earlier traces under $RESULTS_DIR/traces/${MODE}-*"
    export EVOSKILL_EVAL_CONTINUE="$(IFS=:; echo "${PREV_TRACES[*]}")"
    kv Continue "reuse answered questions from ${#PREV_TRACES[@]} earlier run(s): $(for _d in "${PREV_TRACES[@]}"; do printf '%s ' "$(basename "$_d")"; done)"
else
    unset EVOSKILL_EVAL_CONTINUE
fi

TRACE_DIR="${EVOSKILL_TRACE_DIR-$RESULTS_DIR/traces/${MODE}-${SLURM_JOB_ID:-local}}"
[ -n "${EVOSKILL_EVAL_CONTINUE:-}" ] && [ -z "$TRACE_DIR" ] && die "CONTINUE needs traces (EVOSKILL_TRACE_DIR is empty)"
if [ -n "$TRACE_DIR" ]; then
    export EVOSKILL_TRACE_DIR="$TRACE_DIR"
    mkdir -p "$EVOSKILL_TRACE_DIR"
    kv Traces "$EVOSKILL_TRACE_DIR"
fi

echo
echo "Config: $CONFIG"
grep -E '^(name|model|path|type|iterations|concurrency) ' "$CONFIG" | sed 's/^/  /'
echo

# ── Run EvoSkill (uv project lives in the EvoSkill checkout) ─────────────────
# One opencode data dir (opencode.db + logs) per job: servers sharing ~/.local/share/opencode
# race on the DB at startup (500 on POST /session) and delete each other's logs.
# EVOSKILL_DEBUG_CAPTURE=1 below points it at its debug dir instead.
export EVOSKILL_OPENCODE_DATA_HOME="${EVOSKILL_OPENCODE_DATA_HOME:-$RESULTS_DIR/opencode-data-${SLURM_JOB_ID:-local}}"
mkdir -p "$EVOSKILL_OPENCODE_DATA_HOME"
kv "opencode data" "$EVOSKILL_OPENCODE_DATA_HOME"

# ── TEMPORARY evidence capture (EVOSKILL_DEBUG_CAPTURE=1) ─────────────────────
# For the OfficeQA opencode-server death: the server hangs, then dies, and leaves no trace
# (EvoSkill discards its output and opencode's log cleanup deletes the newest logs).
# Writes to $RESULTS_DIR/debug-<mode>-<job>/:
#   opencode-data/        per-job XDG_DATA_HOME for the server (own opencode.db + logs)
#   opencode-server.log   server stdout/stderr + every spawn/kill EvoSkill makes
#   resources.tsv         every 30s: job memory, opencode RSS, pids, port health, OOM kills
if [ "${EVOSKILL_DEBUG_CAPTURE:-0}" = 1 ]; then
    DEBUG_DIR="$RESULTS_DIR/debug-${MODE}-${SLURM_JOB_ID:-local}"
    mkdir -p "$DEBUG_DIR/opencode-data"
    export EVOSKILL_OPENCODE_DATA_HOME="$DEBUG_DIR/opencode-data"
    export EVOSKILL_OPENCODE_SERVER_LOG="$DEBUG_DIR/opencode-server.log"
    kv "Debug capture" "$DEBUG_DIR"
    (
        cg="/sys/fs/cgroup$(awk -F: '$1=="0"{print $3}' /proc/self/cgroup)"
        printf "time\tjob_mem_mb\tjob_mem_max_mb\topencode_rss_mb\topencode_pids\tport\tport_http\tcurl_exit\toom_kill\n" \
            > "$DEBUG_DIR/resources.tsv"
        while true; do
            mem=$(( $(cat "$cg/memory.current" 2>/dev/null || echo 0) / 1048576 ))
            mmax=$(cat "$cg/memory.max" 2>/dev/null); [ "$mmax" = max ] || mmax=$(( ${mmax:-0} / 1048576 ))
            pids=$(pgrep -u "$USER" -f "opencode serve --port" | paste -sd, -)  # --port: never match this sampler
            rss=0; port=""; http="-"; cexit="-"
            if [ -n "$pids" ]; then
                rss=$(ps -o rss= -p "$pids" 2>/dev/null | awk '{s+=$1} END{print int(s/1024)}')
                port=$(ps -o args= -p "${pids%%,*}" 2>/dev/null | grep -o -- '--port [0-9]*' | awk '{print $2}')
            fi
            if [ -n "$port" ]; then
                # exit 7 = refused (dead), 28 = timed out (hung), 0 = answering
                http=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "http://127.0.0.1:$port/config"); cexit=$?
            fi
            oom=$(awk '$1=="oom_kill"{print $2}' "$cg/memory.events" 2>/dev/null)
            printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$(date +%H:%M:%S)" "$mem" "$mmax" "${rss:-0}" \
                "${pids:-none}" "${port:--}" "$http" "$cexit" "${oom:-na}" >> "$DEBUG_DIR/resources.tsv"
            sleep 30
        done
    ) &
    SAMPLER_PID=$!
fi

LOG="$RESULTS_DIR/${MODE}-${SLURM_JOB_ID:-local}.log"
cd "$EVOSKILL_DIR"
# shellcheck disable=SC2206
EXTRA=(${EXTRA_ARGS})
echo "Running: uv run evoskill ${EVO_CMD[*]} --config $CONFIG ${EXTRA[*]:-}"
echo "Log:     $LOG"
set -o pipefail
uv run evoskill "${EVO_CMD[@]}" --config "$CONFIG" "${EXTRA[@]}" 2>&1 | tee "$LOG"
RC=${PIPESTATUS[0]}

# Keep the latest run report next to the log
if [ "$MODE" = run ]; then
    latest="$(ls -t "$RUN_DIR/.evoskill/reports/"*.md 2>/dev/null | head -1)"
    [ -n "$latest" ] && cp "$latest" "$RESULTS_DIR/" && echo "Report: $RESULTS_DIR/$(basename "$latest")"
fi

# Organize the finished run's best skills into a tree (outside EvoSkill)
if [ "${ORGANIZE:-0}" = 1 ] && [ "$MODE" = run ] && [ "$RC" = 0 ]; then
    ORGANIZE_OUT="${ORGANIZE_OUT:-$SKILLTREE_DIR/trees/$RUN_NAME}"
    echo
    # shellcheck disable=SC2206
    ORG_EXTRA=(${ORGANIZE_ARGS:-})
    ORG_ENDPOINT=()
    if [ -n "${ORGANIZER_BASE_URL:-}" ]; then
        :   # explicit organizer endpoint; organize.py reads ORGANIZER_* itself
    elif [[ "$MODEL" == vllm-local/* ]] && [ -n "$VLLM_BASE_URL" ]; then
        # Same server and model as the run. The EXIT trap stops the in-job vLLM only
        # after this block, so the server is still up here.
        ORG_ENDPOINT=(--base-url "$VLLM_BASE_URL" --model "${ORGANIZER_MODEL:-${MODEL#vllm-local/}}")
    else
        ORG_SKIP="run used $MODEL (not vLLM) and ORGANIZER_BASE_URL is unset — not calling a paid API"
    fi
    if [ -n "${ORG_SKIP:-}" ]; then
        echo "WARNING: skipping organizer: $ORG_SKIP" | tee -a "$LOG"
    else
        echo "Organizing skills of $RUN_DIR -> $ORGANIZE_OUT"
        "$SKILLTREE_DIR/.venv/bin/skilltree" organize --run "$RUN_DIR" --out "$ORGANIZE_OUT" --force \
            "${ORG_ENDPOINT[@]}" "${ORG_EXTRA[@]}" 2>&1 | tee -a "$LOG" \
            && "$SKILLTREE_DIR/.venv/bin/skilltree" show "$ORGANIZE_OUT" | tee -a "$LOG" \
            || echo "WARNING: organizer failed (run results are unaffected)"
    fi
fi

# Skill-invocation summary over the per-question traces
if [ -n "${EVOSKILL_TRACE_DIR:-}" ] && [ -d "$EVOSKILL_TRACE_DIR" ]; then
    echo
    python3 "$SKILLTREE_DIR/scripts/summarize_evoskill_traces.py" "$EVOSKILL_TRACE_DIR" || true
fi
{
    echo "run_name=$RUN_NAME bench=$BENCH mode=$MODE model=$MODEL harness=$HARNESS job=${SLURM_JOB_ID:-local} rc=$RC date=$(date -Is)"
} >> "$RESULTS_DIR/runs.tsv"

echo "=== Finished $(date) rc=$RC ==="
exit "$RC"
