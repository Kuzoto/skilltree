---
name: final-answer-discipline
description: 'Enforces a disciplined procedure for producing the final answer to any task, covering answer precision, mandatory structured-JSON termination, and a bounded reasoning budget. Use when about to emit a final answer; when the task asks for a count, quantity, or specific value; when it asks a which/who identification question; when a structured JSON final answer is required; or when multiple turns have been spent investigating without committing to an answer. Strips hedges/qualifiers (over, approximately, about, around, nearly, almost, more than) and redundant units, ensures the structured JSON answer is the last thing produced, and caps investigation at ~6-8 turns before committing to a best-supported answer instead of looping.'
---

# Final Answer Discipline

Apply a disciplined procedure before emitting any final answer. Three rules govern the final output: **precision**, **termination**, and **budget**. Violating any one rule fails the run.

## 1. Answer Precision

Match the answer's form to what the question asks. Emit ONLY the exact value or entity — nothing more.

**Counts / quantities / specific values:** Emit the bare value. Strip every hedge and qualifier.

Qualifiers to strip: `over`, `more than`, `approximately`, `about`, `around`, `nearly`, `almost`, `roughly`, `just over`, `in excess of`, `close to`, `circa`.

Units: strip units the question already implies ("how many airlines..." implies the unit "airlines" — emit the number only). Keep a unit ONLY when the question does not imply it AND the value is ambiguous without it (e.g., `1.4 billion` for a population, where the magnitude needs the unit; the bare `1.4` would be wrong).

**Which / who questions:** Emit only the entity name (proper noun). No descriptor, no full sentence, no preamble.

**Granularity:** Match the expected answer's format. Bare integer when an integer is expected; entity name when an entity is expected.

### Before → After

| Question | Wrong | Right |
|---|---|---|
| How many airlines operate...? | "Over 370 airlines" | `370` |
| How many airlines operate...? | "There are approximately 370 airlines that..." | `370` |
| How many teams are in the NBA? | "More than 30 NBA teams" | `30` |
| Who was the first person to...? | "The first person to do this was Neil Armstrong." | `Neil Armstrong` |
| What is the population? | "approximately 1.4 billion people" | `1.4 billion` |

## 2. Output Termination

End EVERY run by emitting the final answer as a structured JSON object — the last thing produced. Never end with free-form reasoning prose, a partial fragment, or an unanswered "Let me verify..." statement.

Required terminal format:

```json
{"final_answer": <precise value or entity>, "reasoning": <concise justification>}
```

- `final_answer` holds the precise value from Rule 1 (bare number, entity name, etc.).
- `reasoning` holds a concise justification (1–3 sentences) citing the evidence used. For best-effort answers, note that here.
- This JSON object is mandatory and must be the final output of the run. If another output format was explicitly required by the task, use that exact format instead and still make it the last thing produced.

### Before → After

| Wrong (verbose prose ending, no JSON) | Right (structured JSON ending) |
|---|---|
| "After researching, I found that there are over 370 airlines, so the answer is over 370." | `{"final_answer": "370", "reasoning": "Industry sources list 370 commercial airlines operating worldwide."}` |
| (run ends on a reasoning paragraph with no structured answer) | (run ends with the JSON object above) |

## 3. Reasoning Budget / Anti-Looping

Cap investigation at ~6–8 turns. Track turns; when the budget is exhausted, STOP searching and commit.

- **Confirmed before the budget:** Emit the precise JSON answer immediately. Do not pad with extra searches.
- **Not confirmed after the budget:** Commit to the best-supported answer available and emit it in the required JSON format. State in `reasoning` that it is best-effort and cite the strongest available evidence.
- Never emit additional "Let me search / verify / analyze / check one more source..." fragments after the budget is exhausted. These fragments waste turns and never resolve into an answer. A committed best-effort answer beats an uncommitted loop.

### Before → After

| Wrong (looping) | Right (committed) |
|---|---|
| Turn 7: "Let me verify this number with another source..." | Turn 7: `{"final_answer": "370", "reasoning": "Best-effort: two sources converge near 370; exact count varies by inclusion criteria."}` |
| 16 turns of "Let me analyze..." with no JSON answer | Commit at turn ~8 to the best-supported value in JSON |

## Quick checklist before emitting

1. Is the value stripped of hedges/qualifiers and redundant units?
2. Does it match the question's requested form (number vs. entity)?
3. Is the structured JSON the LAST thing emitted?
4. Have I committed (not looped) within the reasoning budget?
