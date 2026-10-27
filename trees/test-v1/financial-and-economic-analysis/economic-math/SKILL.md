---
name: economic-math
description: Canonical toolbox for common economic and financial calculations, ensuring unit‑consistent formulas, precision handling, and step‑by‑step verification.
compatibility: opencode
---

**Rule**: For any economic calculation, first apply `scale_factor` to normalize units, then use the exact formula defined in the Economic Formula Reference, validate each intermediate value (unit check, plausible range), retain the source precision throughout, and round only the final result per the requested `precision`.

**Inputs**
- `metric`: one of `log_growth_rate`, `cagr`, `weighted_moving_average`, `elasticity_midpoint`, `decay_factor`, `percentage_change`.
- `values`: list of numeric values extracted from source tables.
- `periods` (optional): list of period identifiers matching `values`.
- `scale_factor` (optional): multiplier to convert units (e.g., 0.001 for thousands→millions).
- `precision` (optional): integer for decimal places; defaults to the precision of the input data.

**Outputs**
- `result`: numeric answer respecting `precision`.
- `intermediate`: dictionary of key intermediate values for verification.
- `debug`: concise human‑readable explanation of each step.

**Workflow**
1. **Normalize units** using `scale_factor` (if provided).
2. **Apply formula** exactly as defined in the Economic Formula Reference.
3. **Validate** inputs (non‑negative where required) and ensure outputs lie in plausible ranges (e.g., –1 < CAGR < 10 for macro data).
4. **Round** the final `result` according to `precision` or task‑specific rules.
5. Return the structured output.

**Economic Formula Reference**
- `log_growth_rate = ln(value_end / value_start) * 100` (percentage over the whole period).
- `annual_log_growth = ln(value_end / value_start) / n_years * 100`.
- `cagr = (value_end / value_start)^(1/n_years) - 1`.
- `weighted_moving_average = (sum(w_i * x_i)) / sum(w_i)`.
- `elasticity_midpoint = (%ΔQ / %ΔP)` where `%ΔQ = (Q2 - Q1) / ((Q1+Q2)/2)` and `%ΔP` similarly.
- `decay_factor = 1 / (1 + cagr)` when `cagr` is a decimal.
- `percentage_change = (value_new - value_old) / value_old * 100`.

**Examples**
1. **CAGR**: `values = [150, 200]`, `periods = [2018, 2022]` → `n_years = 4`; result ≈ `7.24%`.
2. **Weighted Moving Average**: `values = [10, 12, 11]`, `weights = [0.2, 0.5, 0.3]` → result = `11.4`.
3. **Elasticity (midpoint)**: `Q1=100, Q2=130, P1=20, P2=25` → `%ΔQ = 0.27`, `%ΔP = 0.23`, elasticity ≈ `1.17`.

**Usage**: Invoke this skill with the required inputs; the agent will follow the rule, produce `intermediate` values for debugging, and return the final `result` ready for inclusion in OfficeQA responses.