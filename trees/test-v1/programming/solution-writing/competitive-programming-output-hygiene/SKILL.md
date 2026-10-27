---
name: competitive-programming-output-hygiene
description: Ensures Python solutions for LeetCode/LiveCodeBench-style competitive-programming problems are complete, self-contained, immediately runnable, AND delivered as a parseable JSON envelope whose `final_answer` field is raw Python source. Use whenever producing or finalizing a Python code answer for an algorithmic or competitive-programming problem (LeetCode, LiveCodeBench, Codeforces-style, etc.), or when reviewing a drafted solution before returning it as the final answer. Enforces all imports included (typing names like List/Optional/Dict/Tuple/Set plus stdlib modules like math/collections/heapq/bisect/itertools), the from __future__ import annotations safety net, the `final_answer` JSON field value being raw Python (no ```python fences), the JSON response envelope being a bare JSON object (no ```json fences), proper JSON-escaping of code content, every referenced name defined or imported, and a standalone-import self-check.
---

# Competitive Programming Output Hygiene

Test harnesses for LeetCode/LiveCodeBench-style problems extract the final code string and `exec` it directly. A logically correct algorithm still fails if (a) the module cannot be imported standalone, or (b) the code string cannot be extracted/parsed from the JSON response. Two layers must both be clean:

1. **Code layer** — the Python source itself (imports, syntax, name resolution).
2. **Delivery layer** — the JSON envelope wrapping the `final_answer` field, and the field's value.

## Before / After (code-layer failure: missing import)

**Before — correct algorithm, but fails on import:**

```python
class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        seen = {}
        for i, n in enumerate(nums):
            if target - n in seen:
                return [seen[target - n], i]
            seen[n] = i
        return []
```

`python -c "import solution"` raises `NameError: name 'List' is not defined` because `List[int]` is evaluated when the `def` statement runs (at class-definition time). The test harness never reaches `twoSum`.

**After — self-contained and runnable:**

```python
from __future__ import annotations
from typing import List


class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        seen = {}
        for i, n in enumerate(nums):
            if target - n in seen:
                return [seen[target - n], i]
            seen[n] = i
        return []
```

## Before / After (delivery-layer failure: fenced `final_answer`)

**Before — clean file, but `final_answer` re-fenced when copied into JSON:**

```json
{
  "final_answer": "```python\nfrom __future__ import annotations\nclass Solution: ..."
}
```

The harness does `exec(envelope["final_answer"])`. `exec("```python...")` raises `SyntaxError` on line 1 — the leading triple backticks are not valid Python. **Confirmed via reproduction.** This is the #1 failure mode: the file passed `check_solution.py` (false PASS), but the agent re-wrapped the code in markdown fences when transferring it into the `final_answer` JSON field.

**Correct — `final_answer` value is raw Python source:**

```json
{
  "final_answer": "from __future__ import annotations\nclass Solution: ..."
}
```

The first non-whitespace character of `final_answer` is a Python token (`from`), never a backtick.

## Before / After (delivery-layer failure: fenced JSON envelope)

**Before — entire JSON response wrapped in a ```json fence:**

````
```json
{
  "final_answer": "from __future__ import annotations\nclass Solution: ..."
}
```
````

The harness does `json.loads(response_text)` or scans for a JSON object. A ```json-fenced string raises `JSONDecodeError` ("No JSON object found in opencode response text"). **Confirmed via reproduction.** The JSON object must be the ENTIRE response body — no prose, reasoning, or any text before the { or after the closing } (only optional surrounding whitespace). Put ALL reasoning inside the JSON object's reasoning field. The harness does json.loads(response_text) on the full text; any leading prose makes it fail at char 0 with "No JSON object found in opencode response text" (confirmed via reproduction).

**Correct — bare JSON object in the response:**

```json
{
  "final_answer": "from __future__ import annotations\nclass Solution: ..."
}
```

## Before / After (delivery-layer failure: prose-prefixed JSON)

**Before — valid JSON envelope, but reasoning prose emitted before the `{`:**

```
Looking at this problem, I need to count sequences... All samples pass.

{"final_answer": "from __future__ import annotations\nclass Solution: ...", "reasoning": "Counter-based scan."}
```

The envelope JSON is valid and `final_answer` is clean raw Python — yet `json.loads(response_text)` fails at line 1 col 1 because the text does not START with `{`. The harness reports "No JSON object found in opencode response text". **Confirmed via reproduction:** prose+JSON fails both `check_solution.py --envelope` and `json.loads(full_text)`; the identical envelope emitted as pure JSON passes both. This is the #1 cause of "No JSON object found in opencode response text".

**Correct — the JSON object is the ENTIRE response body (no prose before or after):**

```json
{"final_answer": "from __future__ import annotations\nclass Solution: ...", "reasoning": "Counter-based scan."}
```

`json.loads(response_text)` succeeds. All reasoning lives inside the `reasoning` field.

## Rules

Apply to every Python solution before returning it as the final answer.

1. **Include all imports at the top.** Add an import for every name referenced anywhere — signatures, annotations, and bodies alike. Commonly needed:
   - Typing: `from typing import List, Optional, Dict, Tuple, Set, Deque, Counter, defaultdict` (import only those actually used).
   - Stdlib modules: `import math`, `import heapq`, `import bisect`, `import collections`, `import itertools`, `import functools`, `import string`, `import re`.
2. **Add `from __future__ import annotations` as the first import.** Annotations become strings, so an unresolved type hint can never raise `NameError` at definition time. This is a safety net, not a substitute for rule 1 — add both.
3. **The VALUE of the `final_answer` JSON field must be raw Python source.** It must NOT begin with triple backticks (```python) nor end with triple backticks. The first non-whitespace character of `final_answer` must be a Python token (e.g., `import`, `from`, `class`, `def`), never a backtick. **Critical:** When you transfer validated code from a file into the `final_answer` JSON field, copy the exact source bytes — do NOT re-wrap in markdown fences. Re-fencing the code after validation is the #1 failure mode.
   - Wrong: `final_answer: "```python\nclass Solution:...```"` → `exec` raises `SyntaxError` (confirmed).
   - Correct: `final_answer: "from __future__ import annotations\nclass Solution:..."`.
4. **Ensure syntactic validity and full name resolution.** Every name used — including in annotations — must be imported or defined. Re-read the draft and confirm each identifier resolves.
5. **Run a standalone-import self-check.** Mentally (or actually) verify `python -c "import solution"` succeeds with no `NameError` or `ImportError`. The bundled `scripts/check_solution.py` performs this check deterministically — and in `--envelope` mode it validates the actual `final_answer` string (not just a file), closing the false-PASS gap where a clean file is re-fenced on delivery.
6. **The JSON response envelope must be raw JSON.** The response must contain a bare JSON object (starting with `{`). Do NOT wrap the JSON object in ```json ... ``` markdown fences. A harness that does `json.loads(response_text)` or scans for a JSON object fails with "No JSON object found in opencode response text" when the JSON is fenced (confirmed via reproduction: `json.loads` on a ```json-fenced string raises `JSONDecodeError`). The JSON object must be the ENTIRE response body — no prose, reasoning, or any text before the { or after the closing } (only optional surrounding whitespace). Put ALL reasoning inside the JSON object's reasoning field. The harness does json.loads(response_text) on the full text; any leading prose makes it fail at char 0 with "No JSON object found in opencode response text" (confirmed via reproduction).
7. **Properly JSON-escape code content.** When code placed into `final_answer` contains double quotes (e.g., `if __name__ == "__main__":`), backslashes, or newlines, they must be valid JSON escapes (`\"`, `\\`, `\n`). Verify the assembled JSON object is parseable with `json.loads` before returning. An unescaped quote inside the code string silently breaks JSON parsing.

## Pre-return checklist (5-point)

Before returning the final answer, confirm ALL of the following:

- (a) `final_answer` does NOT start with a backtick (no ```python fence around the code).
- (b) The JSON response object is NOT wrapped in ```json fences (bare JSON, starting with `{`).
- (c) The full JSON is parseable — mentally or actually run `json.loads` on it; an unescaped `"` in the code breaks parsing.
- (d) `final_answer` byte-for-byte equals the code that passed `check_solution.py` (no re-fencing, no edits after validation).
- (e) The response body is ONLY the bare JSON object — no prose or reasoning before `{` or after `}` (all reasoning lives inside the `reasoning` field). `json.loads(response_text)` on the FULL response text must succeed; leading prose is the #1 cause of "No JSON object found in opencode response text".

## Self-check tool

`scripts/check_solution.py` validates a drafted solution and reports:

- markdown code fences wrapping the solution,
- syntax errors,
- names used but not imported or defined (typing or stdlib),
- a load-time `exec` simulation equivalent to `python -c "import solution"`.

Two modes:

**File mode** — validate a `.py` file (or stdin):

```bash
python scripts/check_solution.py path/to/solution.py
python scripts/check_solution.py - < solution.py
```

**Envelope mode** — validate the ACTUAL agent response text. Reads the full response, detects ```json fence wrapping around the JSON object (reports as failure), extracts the `final_answer` string value via `json.loads`, and runs ALL checks (fences, syntax, name resolution, standalone exec) on that extracted string — not on a file. Also reports the exact JSON parse error (including unescaped quotes) if `json.loads` fails:

```bash
python scripts/check_solution.py --envelope path/to/response.txt
python scripts/check_solution.py --envelope - < response.txt
```

Use envelope mode as the final gate: it catches the false-PASS where a clean file was separately re-fenced when copied into the `final_answer` JSON field. Exit code 0 means the solution is self-contained, import-complete, fence-free, and correctly delivered as raw Python in a parseable bare-JSON envelope; fix any reported issue before returning the answer. If the environment cannot run the script, apply the rules and the 5-point pre-return checklist manually.
