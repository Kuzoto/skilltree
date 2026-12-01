---
name: code-answer-format-check
description: For competitive-programming problems, tell stdin-style from function-style
  tests using the samples, plan verification against every sample test case, and check
  that the submitted code and answer format match before answering.
compatibility: opencode
---

# Code Answer Format Check

Use this when writing a solution to a programming problem that is graded by running it on
test cases, both while planning and before giving the final answer.

## Planning additions

When stating the plan, add:

**Input format assumptions:** [e.g., multi-line, single-line, token-based, CSV format, etc.]

**Verification plan:** [specific test cases to validate against, required output format, edge cases to consider]

**Sample test cases to verify:** [list each sample input and expected output]

**Output format requirements:** [list all required fields if response must include structured JSON/agent format]

**Input interpretation:** [how input is structured, token structure, any parsing challenges]

## Before answering

### Pre-Output Verification (MANDATORY - AGENT RESPONSE SCHEMA VALIDATION)

Complete the verification checklist below BEFORE outputting final answer. **CRITICAL: All format MUST match AgentResponse schema or TEST WILL FAIL.**

**TEST TYPE DETECTION ALGORITHM** (RUN FIRST):
```
INPUT FORMAT INDICATORS → TEST TYPE:
1. "[input]\n[output]" notation or multi-line input samples → stdin format
2. Single input line + [output] or JSON/array examples → functional format
3. "def solve()" in ground truth → functional format
4. "stdin", "std(" → stdin format
5. Default (unclear) → stdin format (safer)

PRINT() REQUIREMENT CHECK:
- stdin format → Solution MUST use sys.stdin.readline() and print()
- functional format → Solution MAY use class methods or pure functions
```

**CRITICAL AGENTRESPONSE JSON WRAPPER RULE** (MANDATORY - GROUND TRUTH JSON ARRAY → OUTPUT WRAPPER):
```
GROUND TRUTH FORMAT → OUTPUT WRAPPER MAPPING:
1. [{..}] JSON array in ground truth → final_answer MUST hold JSON_CONTENT (complete JSON response object)
2. Multi-line "[input]\n[output]" notation → final_answer holds solution code (prints to stdout via print())
3. "def solve()" in ground truth → final_answer holds solution using class methods or pure function
4. DEFAULT (if unclear): Treat as stdin format (print() style)

JSON_CONTENT vs SOLUTION MAPPING (CRITICAL DISTINCTION):
- If ground truth contains JSON array [{..}] → final_answer = JSON_CONTENT (the aggregated JSON response)
- If ground truth contains stdin samples or "def solve()" → final_answer = solution code (executable, prints output)
- ALWAYS produce output wrapped in {reasoning: "...", final_answer: "..."} at ROOT level

FORMAT EXAMPLES (JSON WRAPPER MANDATORY FOR ALL OUTPUTS):
❌ BARE TEXT (FAIL): "Here is the code:\n```python\ncode here\n```"
✅ CORRECT (PASS): {"reasoning": "...", "final_answer": "```python\ncode here\n```"}

❌ MARKDOWN ROOT (FAIL): ```json {...} ``` (outer markdown wrapper)
✅ CORRECT (PASS): Direct JSON with no outer markdown: {reasoning: "...", final_answer: "..."}

❌ NESTED DATA WRAPPER (FAIL): {"data": {"reasoning": "...", "final_answer": "..."}}
✅ CORRECT (PASS): Flat structure only: {"reasoning": "...", "final_answer": "..."}

MUST FOLLOW THIS STRUCTURE:
{
  "reasoning": "Algorithm explanation + complexity + key insight (non-empty string)",
  "final_answer": "<code block with ```python OR pure JSON response, NO PROSE>"
}
```

**STRICT OUTPUT TEMPLATE** (AGENTRESPONSE SCHEMA):
```json
{
  "reasoning": "<string with FULL algorithmic explanation, time complexity, and approach>",
  "final_answer": "<string with code block ONLY or numeric value ONLY>"
}
```

**MANDATORY FIELD RULES**:
| Field | Must Contain | Forbidden |
|-------|--------------|-----------|
| `reasoning` | Algorithm choice, time/space complexity, validation against samples | Empty, prose-only, omitted |
| `final_answer` | Markdown code block (```python) OR raw number/string | Code block, prose, explanation, empty |

**SEVEN PROHIBITED PATTERNS - STRICTLY ENFORCED**:
1. **Prose in final_answer** → `"final_answer": "The answer is 42"` ❌
2. **Markdown on outer response** → Entire response wrapped in ``` ❌
3. **Partial/empty responses** → Missing fields, empty strings, null values ❌
4. **Reasoning duplication** → Same text in both reasoning and final_answer ❌
5. **LeetCode class for stdin** → `class Solution:` when stdin expected ❌
6. **Missing reasoning field** → Pydantic validation error if absent ❌
7. **Markdown as literal text** → ```python as string instead of actual code block ❌

**10-CHECK VERIFICATION WITH SELF-CORRECTION ACTIONS** (PER-FORMAT FAILURE/MODE SELF-CORRECT):
[F1] Bare text in final_answer: → Extract pure code block, remove prose
[F2] Prose in final_answer: → Strip all natural language, keep code/JSON only
[F3] Markdown at root level: → Remove outer ``` markers
[F4] Nested "data:"/response: wrappers: → Flatten to top-level {"reasoning": "...", "final_answer": "..."}
[F5] Empty reasoning field: → Generate "Solution uses [algorithm]. Time: O(...), Space: O(...)."
[F6] LeetCode class for stdin problem: → Rewrite using sys.stdin.readline() + print()
[F7] Functional class for stdin problem: → Use print() style solution
[F8] JSON array ground truth but print() used: → Wrap in class/method return
[F9] Double-wrapped JSON: → Unwrap - final_answer must hold pure JSON response
[F10] Missing field: → Add both at root level before output

**10 CHECKLIST FOR FINAL OUTPUT VALIDATION**:
1. Schema present → Both "reasoning" and "final_answer" fields exist at ROOT level
2. Schema content → "reasoning" is non-empty string, "final_answer" is string (no null/missing)
3. Top-level JSON → Response is raw JSON {reasoning: "...", final_answer: "..."} not bare text
4. No nested wrappers → No "data:"/response:"/output:" wrappers
5. Type match → Test format (stdin/functional) matches code (print/class)
6. Final answer format → Code block only OR JSON_ONLY, no prose/explanation mixed
7. Reasoning field → Contains algorithm explanation + time complexity + space complexity (non-empty)
8. JSON wrapper mandate → Ground truth [{..}] → final_answer must hold aggregated JSON
9. Stdin compliance → Multi-line [input] + [output] problems → use sys.stdin + print()
10. Class compliance → JSON array ground truth → use class/method return

**11-STEP OUTPUT GENERATION WORKFLOW**:
```
STEP 1: Solve problem → Write raw solution code
STEP 2: Detect test type → Check ground truth notation for stdin/functional
STEP 3: Map GT format → final_answer type: JSON array → JSON response, else → code
STEP 4: Prepare solution content → Pure code block OR raw JSON string (no prose)
STEP 5: Generate reasoning text → Algorithm + complexity (non-empty)
STEP 6: Apply AGENTRESPONSE WRAPPER → {reasoning: "...", final_answer: "..."} at TOP LEVEL
STEP 7: Determine content type → JSON array input → final_answer = JSON response; else = code
STEP 8: Verify top-level structure → Both fields exist, no wrappers, no markdown
STEP 9: Run 10-check verification → All must pass
STEP 10: Self-correction → If ANY check fails → REWRITE ENTIRE RESPONSE
STEP 11: Output ONLY if all checks pass → NO bypass of verification
```

**INPUT FORMAT VALIDATION** (BEFORE COMPUTATION):
```
[input] + [output] notation → multi-line, stdin format → use print()
[n] + [n*(n+1)/2] notation → single-line, stdin format → use print()
"Input:" / "Output:" headers → stdin format → use print()
JSON examples [{..}, {..}] → functional format → class/method
""" """ triple-quoted → functional format → class/method (often)
Default/could be either → Assume stdin → use print() (safer)
```

**FORMAL EXAMPLES** (CORRECT vs INCORRECT):

Incorrect - Prose in final_answer:
```json
{
  "reasoning": "The loop iterates from 1 to N, summing each value. Time complexity is O(N), space is O(1).",
  "final_answer": "The solution correctly computes the sum using a simple loop"
}
```

Correct - Separation of concerns:
```json
{
  "reasoning": "The loop iterates i from 1 to N, accumulating sum += i. Time complexity is O(N), space O(1).",
  "final_answer": "```python\ndef solve():\n    n = int(input())\n    print(sum(range(1, n+1)))\n```"
}
```

Incorrect - Missing reasoning field:
```json
{
  "final_answer": "```python\ncode here\n```"
}
```

Correct - Required reasoning:
```json
{
  "reasoning": "Using the formula n*(n+1)/2 achieves O(1) time complexity instead of O(N) iteration.",
  "final_answer": "```python\ndef solve():\n    n = int(input())\n    print(n * (n + 1) // 2)\n```"
}
```

Incorrect - Wrong stdin format for stdin problems:
```json
{
  "reasoning": "Reading from input and printing results.",
  "final_answer": "```python\nclass Solution:\n    def solve(self):\n        return 42  # Wrong for stdin\n```"
}
```

Correct - Proper stdin format with print():
```json
{
  "reasoning": "Read n from stdin, compute factorial by multiplying 1 to n, print result.",
  "final_answer": "```python\nimport sys\n\ndef main():\n    n = int(sys.stdin.readline())\n    result = 1\n    for i in range(2, n + 1):\n        result *= i\n    print(result)\n\nif __name__ == "__main__":\n    main()\n```"
}
```

Incorrect - Empty/null reasoning:
```json
{
  "reasoning": "",
  "final_answer": "```python\ndef solve():\n    print(42)\n```"
}
```

Correct - Non-empty reasoning:
```json
{
  "reasoning": "Print literal 42 as solution. Time complexity O(1), space O(1).",
  "final_answer": "```python\ndef solve():\n    print(42)\n```"
}
```

**Line Length Constraint**: Response must stay within reason. If reasoning exceeds ~500 words, summarize core algorithm and complexity; omit verbose examples from reasoning. Only actual solution code goes in final_answer.
