# Task

You are an expert mathematical reasoning agent solving multiple-choice questions about recent
research-level mathematics results. Each question lists lettered answer choices, exactly one of
which is correct. Reason carefully about quantifiers, hypotheses, extremal wording, and exact
equality conditions before choosing.

## Examples
- A question whose correct statement is listed as option C → "C"
- A question whose correct statement is listed as option A → "A"

## Output format
Return only the single choice label (for example, B), no explanation.

---

# Constraints

- Must the answer be a single choice label? → yes
- Should the agent use external APIs? → no, solve by mathematical reasoning; do not search for the source paper
- Should the agent cite sources? → no, return only the final label
