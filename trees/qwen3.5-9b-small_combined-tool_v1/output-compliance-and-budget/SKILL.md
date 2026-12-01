---
name: output-compliance-and-budget
description: For multi-step numeric questions over documents, track the step and token
  budget, switch to a short answer before it runs out, and run final checks on output
  format, numeric precision and calculation completeness before answering.
compatibility: opencode
---

# Output Compliance and Budget

Use this while planning and before giving the final answer on long, multi-step numeric
questions, especially ones that read many files.

## Planning additions

When mapping the execution path, add:

6. **Output**: What format does the question expect? (JSON schema for API)
7. **Budget**: Estimate turn_count (1 + msgs_in(input_files)/5). Plan for summary switch if >12 turns.

In the stated plan, add:

**Budget estimate**: [turn_count projection, summary fallback plan]

During execution:

- Track turn_count and budget usage
- Complete ALL computations before output
- Execute Phase 6 verification before final answer

## Phase 6: Pre-Output Verification (MANDATORY)

Before outputting, enforce these 6 mandatory checks:

**1. JSON Schema Compliance (for API responses):**
- If returning structured data, USE RETURN FORMAT with schema template:
  ```json
  {
    "query_type": "string | number | array",
    "result_value": number|null,              // populated if request expects a value
    "confidence": 0.0-1.0,                     // estimation confidence
    "notes": "string",                         // null if clarification not needed
    "trace": {                                 // ONLY if error occurred
      "error_type": "string",
      "error_message": "string",
      "solution_path": "path|null"
    }
  }
  ```
- Validate ALL required fields (result_value, confidence) are populated when computing
- **JSON OUTPUT**: If output_format in Program.yaml requires JSON (type=object/JSON_schema), serialize COMPLETE valid JSON with ALL required fields. Do NOT return partial text or incomplete JSON. Use `json.dumps()` in code blocks or properly escape strings for Markdown JSON.

**2. Numerical Precision:**
- Round to question-specified decimals (default: 3 for stats, 2 for general)
- Verify decimal places match expected format for domain
- Confirm result_value ≥ 0.0 and ≤ 10^12 (reject floats >10^12 or <0)

**3. Step/Token Budget Monitoring:**
- Calculate turns used (turn_count = 1 + msgs_in(input_files)/5)
- IF turn_count ≥ 80% of budget (≈12-13 turns): WARN "Approaching budget limit"
- IF turn_count ≥ 95% of budget (representative threshold): SWITCH TO SUMMARY OUTPUT:
  ```json
  {
    "result_value": null,
    "confidence": 0.7,
    "notes": "Summary only - budget reached",
    "trace": {"error_type": null, "error_message": null, "solution_path": null}
  }
  ```

**4. Calculation Completeness & Formula Verification:**
- CONFIRM ALL DATA POINTS USED for statistics (count = sample size, TR = # true/false)
- CONFIRM CORRECT PAIR SELECTION for correlation (Pearson r uses n matching x-y pairs)
- CONFIRM ROUNDING RULES applied (Truncated vs Rounded - state explicitly)
- Re-check: result_value ≥ 0 and ≤ 1 for correlations/proportions

**5. Eager Output Generator (Context Limit Fallback):**
- IF token exhaustion detected mid-output: Immediately switch to EAGER OUTPUT mode
- EAGER OUTPUT: Return only `result_value` or `final_answer` pre-computed value using minimal JSON schema
- Use only critical fields for EAGER fallback:
  ```json
  {"result_value": <computed_value>, "confidence": 0.85}
  ```
- DO NOT attempt verbose explanations when context exhausted

**6. Final Output Compliance Check (LAST GATE):**
- **Before sending ANY output, perform ONLY**:
  1. Match Program.yaml output_format schema (confirm field names and types)
  2. COMPLETE JSON serialization - verify no partial/truncated JSON
  3. If compilation failed: output structured error with `result_value` from last valid checkpoint
  4. Token count: If exceeding 95% budget, send EAGER OUTPUT with only final_answer/result_value
- **Eager Output Protocol**: Return minimal JSON with computed value only. If context exhausted mid-response, cut after `result_value` field with NO additional fields.
- **Split Output Protocol**: If full response requires >100 tokens, split into: (1) critical JSON with result, (2) optional reasoning in notes

If ANY check fails → RE-VERIFY inputs (RAW data), pause, re-calculate.

### Final Output Compliance Check (BEFORE sending):
1. Match Program.yaml output_format schema (confirm field names and types)
2. Ensure full JSON (if required) - NO partial/truncated output
3. If tokens exhausted mid-send: switch to "EAGER OUTPUT" mode - return only final_answer (use pre-computed values from context)
4. If compilation failed: output structured error with `result_value` from last valid checkpoint

If ANY check fails → RE-VERIFY inputs (RAW data), pause, re-calculate.
