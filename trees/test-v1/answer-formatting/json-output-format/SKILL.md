---
name: json-output-format
description: Ensures the agent returns its final answer as a syntactically valid JSON object instead of markdown text. Use when the evaluation system or downstream parser expects JSON output, when a task requires structured/parseable responses, or when post-processing needs to extract an answer from the response programmatically.
---

# JSON Output Format

⚠ CRITICAL: Your response will be PARSED as JSON. If it contains ANY markdown text, bold formatting, bullet points, or free-form prose OUTSIDE the JSON object, it will FAIL entirely — even if the answer is correct. NEVER output markdown as your response.

Your ENTIRE response must be a single JSON object — no text before it, no text after it. Do all reasoning internally and put it in the `reasoning` field, then output ONLY the JSON.

## Template

```json
{"answer": <concise answer>, "reasoning": <brief explanation>}
```

- `answer`: The direct, concise answer to the question (string, number, or boolean as appropriate)
- `reasoning`: A brief explanation of how the answer was derived

## Syntax Rules

The output **must** be syntactically valid JSON:

1. **No markdown** — do not wrap in ```json``` code fences or any markdown formatting
2. **No trailing commas** — `{"answer": 42,}` is invalid
3. **Double-quote all keys and string values** — single quotes are invalid in JSON
4. **No comments** — JSON does not support `//` or `/* */`
5. **Proper escaping** — escape inner quotes with `\"`, newlines with `\n`
6. **Your response must start with `{` and end with `}`** — nothing else outside these characters

## Self-Check

Before submitting, verify: Does your response start with `{` and end with `}`? If not, rewrite it now as a single JSON object.

## Examples

**Wrong — markdown reasoning with no JSON:**
```
Based on my analysis, the answer is **42**. Here's my reasoning:

| Step | Calculation |
|------|-------------|
| 1    | 144 ÷ 12   |
| 2    | Result: 12 |

- First, I divided 144 by 12
- The result is 12 years
- Therefore the answer is 12 years
```

**Wrong — plain text with no JSON:**
```
The answer is 12 years. This is calculated by dividing 144 by 12.
```

**Right — valid JSON:**
```json
{"answer": "12 years", "reasoning": "144 divided by 12 equals 12"}
```

**Wrong — markdown-wrapped JSON:**
```
```json
{"answer": 12, "reasoning": "144 / 12 = 12"}
```
```

**Right — bare JSON:**
```
{"answer": 12, "reasoning": "144 / 12 = 12"}
```

**Wrong — trailing comma:**
```
{"answer": 42,"reasoning": "computed",}
```

**Right — no trailing comma:**
```
{"answer": 42, "reasoning": "computed"}
```
