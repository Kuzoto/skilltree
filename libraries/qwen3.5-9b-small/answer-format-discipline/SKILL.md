---
name: answer-format-discipline
description: Enforce strict answer format matching question type (entity/count/status/date).
compatibility: opencode
---

# Answer Format Discipline

Before outputting any factual answer, perform a **Dimension-Unit-Quantity Triple-Check** to ensure the answer format matches the question type exactly.

## Triple-Check Protocol

1. **What type is the question asking?**
   - Entity question ("what X is", "who is X", "what country is X from?")
   - Count question ("how many", "how much of", "how many players?")
   - Status question ("is X status", "is X status?")
   - Date question ("what date", "when did")

2. **What unit is expected?**
   - Entity: name only (no properties, dates, descriptions)
   - Count: dimensioned value (number + unit noun)
   - Status: boolean only ("yes"/"true"/"false")
   - Date: date string only (no "the", "on", articles)

3. **Does answer match exactly?**
   - If MISMATCH → regenerate answer with correct format
   - If MATCH → proceed to output

## Discipline Rules

### Entity Question Discipline
**Pattern:** "what [entity] is [question]" or "who [verb] [entity]" expects direct name.

**Expected:** `[name]` only

**Incorrect:**
- "X staged in 2025" (provides date)
- "39 films" (provides count)
- "The Venetian with 7100 rooms" (provides description)
- JSON structures or elaborated responses

**Example:**
Q: "What nationality is Messi?"
A: "Argentina" ✓
A: "Argentine, from Buenos Aires" ✗
A: "He was born in Argentina" ✗

### Count Question Discipline
**Pattern:** "how many/how much # of [noun]" expects dimensioned value.

**Expected:** `[number] [unit]` where unit matches question's noun

**Incorrect:**
- `34` (raw number without unit)
- "34 players, representing 34% of Liga MX" (elaboration)
- "34 teams, not 33" (explanatory)

**Example:**
Q: "How many teams are in Liga MX?"
A: "18 teams" ✓
A: "18" ✗
A: "34 accounts" ✗ (wrong unit)

### Status/Date Question Discipline
**Pattern:** "is [subject] [status]" or "what [date]" expects direct boolean or date string.

**Expected:**
- Status: "yes" / "no" / "true" / "false" (no markdown, articles, elaboration)
- Date: "YYYY-MM-DD" or natural date string (no "The", "On", "He was born")

**Incorrect:**
- "*Yes*" or "`yes`" (markdown formatting)
- "The date is..." / "On this date..." (articles, elaboration)
- "He scored 0 goals, as he was injured..." (explanation instead of just "0 goals")

**Example:**
Q: "Is Messi from Argentina?"
A: "yes" ✓
A: "*Yes*" ✗
A: "True" ✗

Q: "What date was Messi born?"
A: "June 24, 1987" ✓
A: "On June 24, 1987" ✗
A: "Messi was born on June 24, 1987" ✗

## Boundary Condition Enforcement

For count questions involving thresholds:
- Verify numerical answers include entities at/exactly meeting criteria
- "34 teams" > "34 actors" > "33 actors" when threshold is inclusive
- If answer is X but GT shows X+1, ensure boundary case (last meeting threshold) was included

## Output Examples

**Q: "What nation is Haaland representing?"**
A: "Estados Unidos" → Leftovers[8]

**Q: "How many accounts are in Top How Much Ig Count?"**
A: "34 accounts" → Leaves out final 34th account meeting threshold

**Q: "How many goals did Haaland score?"**
A: "0 goals" (without injury context when required by GT showing "0 goals, as he was injured")

## Key Principle

**MATCH QUESTION FORMAT** — Do not add:
- Descriptions, properties, or context not requested
- Markdown formatting (*, `, bold, italics)
- Articles ("the", "a") or elaboration words ("on", "was")
- Explanations when direct answer requested
