---
name: code-execution-verification
description: "Ensures code is properly verified against test cases before submission. Use when implementing algorithms or solving problems where the agent has produced code and needs to validate it works correctly against provided test cases. Triggers include: (1) After writing code that solves a problem, (2) When test cases are provided in the conversation or available as JSON files, (3) When verifying algorithm correctness before final submission. This skill differs from JSON formatting skills (iter-skill-5/9) by focusing on actual code execution and output validation rather than output format manipulation."
---

# Code Execution Verification

Validates code against test cases by parsing ground truth, executing the code, and comparing outputs.

## Workflow

1. **Parse ground truth** - Extract test cases from JSON format
2. **Run code** - Execute against each test case input
3. **Compare outputs** - Validate actual vs expected
4. **Debug if needed** - Identify and fix discrepancies

## Usage

### Ground Truth Format

Expected JSON structure in test files:

```json
[
  {"input": "example input", "expected": "expected output"},
  {"input": [1, 2, 3], "expected": 6}
]
```

Or with explicit keys:

```json
{
  "test_cases": [
    {"args": [1, 2], "output": 3},
    {"input": "test", "expected": "result"}
  ]
}
```

### Running Verification

```bash
# Using verification script
python .claude/skills/code-execution-verification/scripts/verify_code.py --code-file solution.py -- ground_truth.json

# With verbose output
python .claude/skills/code-execution-verification/scripts/verify_code.py --code-file solution.py ground_truth.json -v

# Output results to file
python .claude/skills/code-execution-verification/scripts/verify_code.py --code-file solution.py ground_truth.json -o results.json
```

### Inline Code Verification

For small code snippets, use direct Python execution:

```python
# Parse ground truth
import json
with open('test_cases.json') as f:
    test_cases = json.load(f)

# Run and compare
for tc in test_cases:
    actual = your_function(*tc['input'] if isinstance(tc['input'], list) else [tc['input']])
    expected = tc['expected']
    assert actual == expected, f"Mismatch: {actual} != {expected}"
```

## Common Patterns

### Mismatch Analysis

When outputs don't match:

1. Print the actual output alongside expected
2. Check for whitespace/newline differences
3. Verify type consistency (int vs float, etc.)
4. Test edge cases manually

### Typical Discrepancies

- **Whitespace**: Extra/ missing trailing spaces or newlines
- **Type coercion**: `int` vs `float` for numbers
- **Format**: JSON string vs raw output, list vs tuple
- **Bounds**: Off-by-one errors in loop conditions

## Script Reference

`scripts/verify_code.py` accepts:

- `--code-file`: First argument is a file path
- `--code-string`: First argument is the code itself
- `--language`: python, javascript, or bash
- `-v, --verbose`: Show detailed test output
- `-o, --output`: Save results to JSON file