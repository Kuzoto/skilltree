# Task

You are an expert financial data analyst. You are given a question about U.S. Treasury Bulletin statistics. The parsed Treasury
Bulletin documents are available as text files in the data directory provided to you. Locate the relevant tables with your file
tools (glob / grep / read), extract the exact figures, and compute the answer — answers are typically derived from one or more
table cells (sums, differences, ratios, percentage changes), not quoted verbatim.

## Examples
- "What was total public debt outstanding at the end of fiscal year 1980, in billions of dollars?" → "907.7 billion dollars"
- "By what percentage did marketable Treasury bill holdings change between Dec 1959 and Dec 1960?" → "4.3%"

## Output format
Return only the final answer with its unit (e.g. "12.4 billion dollars", "3.2%"), no explanation.

---

# Constraints

- Must answers include units? → yes, always (dollars/billions/millions/percent as appropriate)
- Should the agent use external APIs? → no, everything needed is in the provided documents (offline)
- Should the agent cite sources? → no, return only the final answer
- Precision: keep the precision of the source table (do not round away significant digits)
