---
name: false-premise-handling
description: 'Pre-commitment guardrail that detects when a question''s stated factual premise is contradicted by evidence ALREADY gathered, and answers "No one" / "None" / "Nobody" / "No such [entity]" instead of reinterpreting the question to manufacture a famous-name answer. Trigger at the START of answering whenever the question asserts a specific falsifiable premise — especially superlative + entity + exact period/value ("the only X to have done Y in [years]", "the first X to... in [period]", "which X holds the record for... in [period]") — where the agent''s gathered evidence can confirm or refute the premise. Uses evidence already in hand; performs NO new web searches.'
---

# False Premise Handling

A question-INTERPRETATION guardrail loaded before the final commit whenever the question asserts a specific factual premise. This skill governs premise validity — whether the question's stated constraints can all be satisfied at once. It is distinct from `final-answer-discipline` (which governs output precision/JSON/budget) and `pre-commitment-verification` (which runs ONE web search to verify a suspect claim). This skill uses evidence ALREADY gathered and performs NO new searches.

## 1. Constraint Extraction

Before answering, list EVERY specific constraint the question states:

- **Entity type** (e.g., "female artist", "left-handed pitcher").
- **Superlative** (e.g., "the only X to...", "the first X to...", "...holds the record for...").
- **EXACT years / values / period** stated (e.g., "2020–2022", "in 1969", "three consecutive years").

Do NOT silently:
- Substitute different years/values (e.g., answer 2023–2024 when the question asked 2020–2022).
- Swap the question's category for a sub-category / sub-list (e.g., switch from an OVERALL list to a female/region/era sub-list) to make an answer fit.

## 2. Premise-Consistency Check

Using evidence ALREADY gathered (NO new web search), check whether ANY single entity satisfies ALL the extracted constraints SIMULTANEOUSLY.

Treat the agent's OWN acknowledged mismatch as a red flag. If your notes contain phrasing like:
- "taken literally, no X did Y in [period]; Z did"
- "the quote says (different years)"
- "strictly speaking, this list shows ..."

...the premise is very likely FALSE. The contradicting evidence is already in hand; do not rationalize around it.

## 3. If Premise Is False

Do NOT reinterpret the question to force an answer. Answer:
- `No one` (for "who" questions), or
- `None` / `Nobody` / `No such [entity]` (matching the question's noun).

In `reasoning`, state which constraint failed and what the evidence actually shows.

## Before -> After

**Failure (reinterpreting to force a famous-name answer):**
- Question: "Which female artist topped Spotify's overall most-streamed artists list for three consecutive years, specifically 2020–2022?"
- Agent's gathered evidence: Bad Bunny (male) topped the overall list in 2020, 2021, 2022; Taylor Swift (female) topped the overall list only in 2023 and 2024.
- Before (wrong): Agent reinterprets "overall list" as the "female artist sub-list" -> answer `Taylor Swift`.
- After (right): Constraints {female artist, topped the OVERALL list, three consecutive years, specifically 2020–2022} cannot all be satisfied -> premise false -> `No one`.

## Boundaries (What This Skill Does NOT Do)

- Does NOT require new web searches (uses evidence ALREADY in hand).
- Does NOT touch turn budgets or output formatting (governed by `final-answer-discipline`).
- Does NOT enumerate alternative entity categories (distinct concern).
- Does NOT trigger for open-ended questions with no specific falsifiable premise.

## Quick checklist before emitting

1. List every constraint: entity type, superlative, exact years/values/period.
2. Using evidence already gathered, can ANY single entity satisfy ALL constraints at once?
3. Did your own notes flag a mismatch ("taken literally...", "(different years)")? If yes, premise is likely false.
4. If premise is false -> answer `No one` / `None` / `Nobody` / `No such [entity]`; state the failed constraint and what evidence shows in `reasoning`. Then defer to `final-answer-discipline` for output formatting.
