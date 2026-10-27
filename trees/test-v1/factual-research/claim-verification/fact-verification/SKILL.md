---
name: fact-verification
description: Cross-verify specific numerical or factual claims before providing final answers. Use when the agent finds a specific number, date, statistic, or factual claim from a secondary source (e.g., Wikipedia, news articles, blogs) and needs to confirm accuracy. Applies to questions about membership counts, company revenue, population statistics, organizational data, or any verifiable quantitative claim. Triggers when a specific numerical or factual assertion is retrieved from web search results, particularly from encyclopedic or aggregator sources.
---

# Fact Verification

Improve accuracy of factual claims by cross-referencing secondary sources against primary sources.

## Verification Workflow

When a specific numerical or factual claim is found from a secondary source, follow these steps:

1. **Classify the claim** — Determine the claim type (membership count, revenue figure, population stat, date, etc.) and whether a primary/official source likely exists for it.

2. **Identify the primary source** — Determine the most authoritative original source for this type of claim. See [authority-hierarchy.md](references/authority-hierarchy.md) for common claim-type-to-primary-source mappings. If no clear primary source exists, skip to step 4.

3. **Check the primary source** — Search for and retrieve the claim directly from the identified primary source (e.g., organization's official website, government database, regulatory filing). Prefer the most recent data available.

4. **Cross-reference with at least one additional independent source** — Find at least one more independent source that reports the same claim. Independent means not citing or deriving from the same origin (e.g., two Wikipedia mirrors are not independent).

5. **Resolve conflicts** — When sources disagree:
   - Prefer primary over secondary sources
   - Prefer more recent over older sources
   - Prefer official over unofficial sources
   - If conflict persists, report the range and note the discrepancy

6. **Report from the most authoritative source** — State the verified figure and cite the source. Note any discrepancy with the initially found figure.

## When to Apply

Apply this workflow when answering with:
- Specific numbers (counts, totals, figures)
- Specific dates (founding, closure, change)
- Specific statistics (rates, percentages, rankings)
- Organizational data (membership, size, structure)

Do NOT apply for:
- Subjective opinions or analysis
- Qualitative descriptions without specific figures
- Claims already sourced from primary/official data

## Examples

**Example 1: IATA membership count**
- Initial finding: "IATA has 367 member airlines" (Wikipedia)
- Step 2: Primary source → iata.org
- Step 3: iata.org states 370 members
- Step 4: Cross-reference confirms 370 from industry report
- Step 5: Primary source (iata.org) is more authoritative than Wikipedia
- Result: Report 370, citing iata.org

**Example 2: Company revenue**
- Initial finding: "$50B revenue" (Forbes article)
- Step 2: Primary source → SEC 10-K filing
- Step 3: 10-K reports $48.2B
- Step 4: Annual report on company site confirms $48.2B
- Step 5: SEC filing is authoritative; Forbes rounded
- Result: Report $48.2B, citing SEC filing

**Example 3: Country population**
- Initial finding: "67 million" (Wikipedia citing 2020 census)
- Step 2: Primary source → National statistics office
- Step 3: Official 2023 estimate is 68.1 million
- Step 4: UN demographic yearbook confirms ~68M
- Step 5: Official estimate is more recent than 2020 census figure
- Result: Report 68.1M (2023 estimate), citing national statistics office

## Resources

### references/
- **authority-hierarchy.md** — Common claim types mapped to their primary/official sources. Consult this when determining which source is most authoritative for a given claim type.
