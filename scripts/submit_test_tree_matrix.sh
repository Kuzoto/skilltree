#!/bin/bash
# Submit the test-tree comparison for Qwen3.5-9B on one GPU each (in-job vLLM, no API):
# {base, SkillFT LoRA} x {tree, tool, inject}, all over the same 19 skills (trees/test-v1),
# scored on seal-hard-aligned's val split (SKILL_VAL_RATIO keeps test unread).
#
#   scripts/submit_test_tree_matrix.sh            # submit all 6
#   DRY_RUN=1 scripts/submit_test_tree_matrix.sh  # print the sbatch lines only
#   MODELS="ft16k" MODES="tree tool" scripts/submit_test_tree_matrix.sh   # a subset
#
# Env: MODELS (base ft16k)  MODES (tree tool inject)  TAG (v1)  plus any sbatch_evoskill.sh knob.

set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
TREE="${TREE:-trees/test-v1}"
# models/... is rebased onto $SKILLFT_MODELS (Turbo) inside the job by skilltree_resolve_adapter.
ADAPTER="${ADAPTER:-models/qwen3.5-9b-skill-v2-assistant-16k/adapter}"

for model in ${MODELS:-base ft16k}; do
    for mode in ${MODES:-tree tool inject}; do
        lora=(); tag="qwen3.5-9b"
        if [ "$model" = ft16k ]; then
            lora=(LORA_ADAPTER="$ADAPTER" LORA_NAME=skill-ft-16k); tag="qwen3.5-9b-ft16k"
        fi
        skills=(SKILLS_FROM_TREE="$TREE")
        [ "$mode" = tree ] && skills=(SKILLTREE="$TREE")
        env BENCH=seal-hard-aligned MODE=eval-baseline-test SKILL_VAL_RATIO="${SKILL_VAL_RATIO:-0.3}" \
            SKILL_MODE="$mode" "${skills[@]}" SEED_SKILLS=0 SKILL_SCOPE="${SKILL_SCOPE:-project}" \
            SEARCH="${SEARCH:-serper}" DISABLE_TOOLS="${DISABLE_TOOLS-question}" \
            VLLM_MODEL=Qwen/Qwen3.5-9B "${lora[@]}" \
            VLLM_GPUS=1 VLLM_MAX_MODEL_LEN="${VLLM_MAX_MODEL_LEN:-131072}" \
            CONCURRENCY="${CONCURRENCY:-2}" TIMEOUT_SECONDS="${TIMEOUT_SECONDS:-1800}" \
            SBATCH_TIME="${SBATCH_TIME:-12:00:00}" TOOL_TURN_LIMIT="${TOOL_TURN_LIMIT:-50}" \
            RUN_NAME="${tag}_sealhard_${mode}_testtree_${TAG:-v1}" \
            scripts/submit.sh evoskill
    done
done
