---
name: code-testing
description: "**ALWAYS USE** when solving coding problems. This skill is MANDATORY for any task involving code that needs validation (programming challenges, algorithms, LeetCode, competitive programming, etc.). Testing is NOT optional."
---

# Code Testing

## Overview

This skill provides a MANDATORY workflow for testing and validating code solutions. You MUST complete ALL steps before submitting any solution.

## CRITICAL: Before Providing Your Final Answer

You MUST complete ALL of the following steps before submitting your solution:

- ☐ Extracted all test cases from problem statement or ground truth
- ☐ Created a test harness that runs all test cases
- ☐ Executed the test harness
- ☐ Verified that ALL test cases PASS
- ☐ If any tests failed: debugged, fixed, and re-tested until all pass

**DO NOT provide your final answer until this checklist is complete.**

Testing is MANDATORY—never skip this workflow.

## Core Testing Workflow

These are sequential REQUIRED steps, not optional suggestions. You MUST complete each step in order.

### STEP 1 (REQUIRED): Parse Test Cases

Extract all test case information from the problem statement or ground truth:

- **Inputs**: Identify each test case's input parameters, arguments, or data
- **Expected outputs**: Note the correct output for each test case
- **Format**: Understand the input/output data types and structure

**CRITICAL**: If ground truth is provided in JSON format like `[{"input": ..., "output": ...}]` or `[{"input": ..., "expected": ...}]`, you MUST parse this structure to extract all test cases. Do not skip this step.

For problems with inline examples like "Example 1: Input: [1,2,3], Output: 6", extract these systematically.

You MUST extract ALL test cases—partial extraction is considered a failure.

### STEP 2 (REQUIRED): Create a Test Harness

Write a simple test script that validates your solution:

**REQUIRED components:**
- Import or define the solution function/class
- For each test case:
  - Set up the inputs
  - Call the solution
  - Compare actual vs expected output
  - Report pass/fail with clear formatting

**REQUIRED output format:**
```
Test 1: PASS
Test 2: FAIL - Expected [1,2,3], got [1,2,2]
Test 3: PASS
```

Keep the test harness simple and focused. The goal is validation, not production-grade testing infrastructure.

### STEP 3 (REQUIRED): Execute Tests

You MUST run the test harness and capture the complete output:
- Execute the test script
- Check for runtime errors (crashes, exceptions)
- Review all test results

**DO NOT proceed to final answer without completing this step.**

### STEP 4 (REQUIRED): Verify Results

Check if all test cases pass:

- **All passing**: Solution is verified for provided tests—proceed to final answer
- **Some failing**: You MUST proceed to Step 5 (Debug Failed Tests)
- **Runtime errors**: You MUST fix the error before analyzing test results

**CRITICAL**: If ANY tests fail, you MUST NOT submit your solution. Proceed to Step 5.

### STEP 5 (REQUIRED IF TESTS FAIL): Debug Failed Tests

When tests fail, you MUST systematically debug the solution:

1. **Analyze the failure**: Compare expected vs actual output
   - Is the output format wrong?
   - Is the logic incorrect?
   - Are there edge cases not handled?

2. **Identify the bug**: Trace through the failing test case
   - Add print statements if needed
   - Check boundary conditions
   - Verify algorithm correctness

3. **Fix the code**: Update the solution to address the bug

4. **Re-test**: Run the test harness again to verify the fix
   - Ensure the previously failing test now passes
   - Confirm other tests still pass (no regressions)

5. **Repeat**: If tests still fail, return to step 1

**You MUST continue this loop until ALL tests pass. Do not submit a solution with failing tests.**

## Key Principles (MANDATORY)

- **Testing is MANDATORY—never skip**: You MUST NOT consider a solution complete without running tests
- **Test early**: Write and run tests as soon as you have initial code
- **Clear output**: Use consistent, readable test result formatting
- **Debug systematically**: Don't guess—analyze failures methodically
- **All tests MUST pass**: Partial success is failure—fix all failing tests before submitting
- **Keep it simple**: Test harnesses should be straightforward and focused on validation

## Example 1: Two Sum Problem

**Problem**: Given an array of integers `nums` and an integer `target`, return indices of two numbers that add up to `target`.

**Test cases**:
```
Input: nums = [2,7,11,15], target = 9
Output: [0,1]

Input: nums = [3,2,4], target = 6
Output: [1,2]
```

**Test harness** (Python):
```python
def two_sum(nums, target):
    # Solution code here
    ...

# Test harness
test_cases = [
    ([2,7,11,15], 9, [0,1]),
    ([3,2,4], 6, [1,2])
]

for i, (nums, target, expected) in enumerate(test_cases, 1):
    result = two_sum(nums, target)
    if result == expected:
        print(f"Test {i}: PASS")
    else:
        print(f"Test {i}: FAIL - Expected {expected}, got {result}")
```

**Execution and verification**: Run the script, check that both tests pass.

## Example 2: String Reversal

**Problem**: Reverse a string.

**Test cases** (JSON format):
```json
[
  {"input": "hello", "expected": "olleh"},
  {"input": "world", "expected": "dlrow"},
  {"input": "", "expected": ""}
]
```

**Test harness** (JavaScript):
```javascript
function reverseString(s) {
    // Solution code
    ...
}

const testCases = [
    {input: "hello", expected: "olleh"},
    {input: "world", expected: "dlrow"},
    {input: "", expected: ""}
];

testCases.forEach((tc, i) => {
    const result = reverseString(tc.input);
    if (result === tc.expected) {
        console.log(`Test ${i+1}: PASS`);
    } else {
        console.log(`Test ${i+1}: FAIL - Expected "${tc.expected}", got "${result}"`);
    }
});
```

**Debug example**: If Test 3 fails with `"Test 3: FAIL - Expected "", got undefined"`, the bug is likely that the solution doesn't handle empty strings. Fix: add a check for empty input.

## Testing Best Practices (REQUIRED)

- **Parse carefully**: You MUST extract test cases correctly from the problem format
- **Match output format**: Your solution's output MUST match the expected format exactly (arrays vs lists, strings vs numbers, etc.)
- **Run all tests**: Don't stop at the first passing test—you MUST verify all cases
- **Test incrementally**: For complex solutions, test components individually before integration
- **Handle edge cases**: Empty inputs, single elements, maximum values, negative numbers
- **Print intermediate values**: When debugging, output intermediate steps to trace logic
- **Focus on provided tests**: Ensure all provided test cases pass before considering edge cases

## Common Pitfalls (CRITICAL TO AVOID)

- **Skipping tests**: NEVER submit without testing—this is the most critical error
- **Ignoring failed tests**: If a test fails, the solution is INCORRECT and MUST be fixed
- **Modifying test cases**: Don't change expected outputs to match your code—fix your code
- **Testing only happy paths**: Consider failure cases and edge conditions
- **Incomplete test harness**: You MUST include all provided test cases
- **Manual verification only**: Code inspection is NOT sufficient—you MUST execute tests
