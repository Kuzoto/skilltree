---
name: answer-validation
description: Validates factual answers by grounding them in up‑to‑date data, ensuring correct units, and returning a structured JSON output within token limits.
compatibility: opencode
---

**Rule:** For any question that expects a concrete factual answer (number, name, date, duration, etc.), the agent must invoke the *answer‑validation* skill to:
- Classify the question and decide whether external data is needed.
- Perform a web search if required and extract the relevant fact.
- Validate the extracted value (range plausibility, unit presence, canonical conversion).
- Produce a brief reasoning snippet describing the source and verification steps.
- Return the result as JSON `{ "final_answer": "...", "reasoning": "..." }` ensuring the combined token count stays below 1500.

### Workflow
1. **Classify** the query (type, domain, need for external data).
2. **Search** using `websearch` (or `webfetch`) when up‑to‑date information is needed.
3. **Extract** the fact from top results (regex or LLM extraction).
4. **Validate**:
   - Numeric: check against plausible ranges.
   - Time/Duration: ensure a unit, convert to a canonical unit (seconds, days, etc.).
   - Counts: cross‑check with any tabular source when available.
5. **Reason**: generate a concise explanation of the source and validation.
6. **Structure** the output JSON and verify token limit.

### Examples
- **Number**: `Question: "What is the current population of Canada?"`
  ```json
  {"final_answer": "38.1 million", "reasoning": "World Bank 2024 estimate, rounded to one decimal place; population plausibly within 30‑45 million range."}
  ```
- **Duration**: `Question: "How long does a typical marathon take for elite runners?"`
  ```json
  {"final_answer": "2 hours 2 minutes", "reasoning": "Top 10 finish times 2023‑2024, converted to hours/minutes; unit present and realistic for elite marathoners."}
  ```
- **Date**: `Question: "When was the latest version of Python released?"`
  ```json
  {"final_answer": "2024‑10‑01", "reasoning": "Python.org release notes, latest stable version 3.13.0 released on 2024‑10‑01."}
  ```

**Note:** If the answer cannot be reliably sourced or validated, respond with a JSON indicating uncertainty: `{ "final_answer": "unknown", "reasoning": "No reliable recent source found." }`.
