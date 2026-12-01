---
name: exact-entity-criteria-check
description: Before answering a who/what/which question with an exact entity, count or
  date target, write every filtering condition from the question as a checklist, re-apply
  all of them to each candidate, and verify boundaries and that no other candidate also
  qualifies.
compatibility: opencode
---

# Exact-Entity Criteria Check

Use this when a question asks for one exact entity, count or date that must satisfy several
conditions at once (type, time boundary, place, threshold).

## Critical Pre-Execution Checks (for Exact-Entity Questions)

**BEFORE executing, verify:**

### Step 1: Define ALL Filtering Criteria (as an explicit checklist)

For questions like "who/what/which" with numerical targets:
- Extract EVERY filtering condition from the question text
- Write out a complete checklist (not just detect them):
  * `[CRITERION] entity type` (e.g., "Partners Group")
  * `[CRITERION] temporal/boundary condition` (e.g., "latest as of Jan 2023")
  * `[CRITERION] geographic constraint` (e.g., "non-US firms only")
  * `[CRITERION] target value` (e.g., "acquired in 2020")
  * `[CRITERION] numerical threshold` (e.g., "death count > 0")
- If any condition is ambiguous → state interpretation explicitly

### Step 2: Candidate Filtering → Re-apply ALL Criteria

For each candidate that partially matches:
- Apply EVERY criterion from the checklist (do NOT stop at partial match)
- County-only: exclude candidates based on ANY single failing condition
- Geographic-only: verify jurisdiction in criterion list
- Temporal-only: verify date falls within ALL temporal bounds
- If candidate fails ANY criterion → discard immediately

### Step 3: Termination Verification

Before selecting final answer:
- **Exact Match Check**: Verify the selected candidate passes ALL checklist items
- **Boundary Check**: Did I verify the temporal/spatial boundary correctly?
- **Termination Check**: Could any other candidate also satisfy ALL criteria?
- **Completion Check**: Have I exhausted ALL candidates (not stopped early)?

- **CRITICAL**: If ANY termination check fails → STOP and re-evaluate
- This enforces Factual-precision-patterns (criterion detection) with mandatory execution-time enforcement
- Prevents passing partial matches without full criterion application
- Notice: This is mandatory for COUNT/ENTITY exact questions (NOT general reasoning)
- Factual-precision-patterns maps criteria; brainstorming enforces pre-execution application

- ALWAYS re-apply exact matching criteria before selecting final answer
