---
name: superlative-comparative-claim-verifier
description: "Verifies claims involving superlatives or definitive counts to prevent inaccurate statements. Use when responding with numerical or comparative claims that require exhaustive verification. Trigger conditions - (1) Claim contains superlatives like highest/lowest/most/least/first/last/largest/smallest/maximum/minimum, (2) Claim contains definitive counts like totals X/there are X/X items/X players/people/airlines, (3) Claim uses definitive enumeration like the following X items. Before making any superlative or definitive count claim, apply the verification steps in this skill."
---

# Superlative & Comparative Claim Verifier

## Core Principle

**Do NOT make definitive superlative or count claims without exhaustive verification.**

## Trigger Detection

Apply this skill when claims contain:

- **Superlatives**: highest, lowest, most, least, first, last, largest, smallest, maximum, minimum, greatest, best, worst
- **Definitive counts**: totals X, there are X, X items, X players, X people, X airlines, etc.
- **Definitive enumeration**: the following X items

## Required Verification Steps

### For Superlative Claims

1. **Exhaustiveness Check**: Before claiming "X is the highest/most/largest", verify ALL candidates were considered. For time-based claims (e.g., "2019 had the highest cases"), verify the authoritative source covers all periods.
2. **Source Verification**: Verify the claimed value against authoritative source for each candidate.
3. **Confidence Threshold**: If uncertainty exists about exhaustiveness, **do not make the superlative claim**.

### For Definitive Count Claims

1. **Completeness Check**: For claims like "totals 8" or "there are 8 items", verify the enumeration is complete for the stated scope/time period.
2. **Source Review**: Confirm the source lists all items and no items are missing.
3. **Uncertainty Acknowledgment**: If completeness cannot be verified, acknowledge potential incompleteness.

## Response Templates

### Superlative Claims (Verified)

```json
{
  "claim": "X is the highest [category]",
  "verified_response": "According to [authoritative source], X has [value], which is higher than all other candidates verified: [list candidates and values]."
}
```

### Superlative Claims (Incomplete Verification)

```json
{
  "claim": "X is the highest [category]",
  "incomplete_response": "Based on available data, X appears to be among the highest with [value], but verification was incomplete—additional candidates may exist that were not reviewed."
}
```

### Count Claims (Verified)

```json
{
  "claim": "totals 8 items",
  "verified_response": "Confirmed [8] items from [source] reviewed on [date]; list includes [items]."
}
```

### Count Claims (Incomplete)

```json
{
  "claim": "totals 8 items",
  "incomplete_response": "Based on [source], [8] items confirmed; actual count may be higher if additional items exist that were not listed."
}
```

## Examples

| Avoid | Correct |
|-------|---------|
| "2019 had the highest measles cases" | "According to WHO data, 2019 reported ~869,770 cases. Verification needed: confirm whether any year had higher cases and that WHO is the authoritative source for all years." |
| "8 players scored 60+" | "8 players confirmed from Wikipedia list (source reviewed [date]). Verification needed: confirm list is complete for stated period." |
| "This is the largest airline" | "Based on [source], Airline X has [Y] passengers. Verification needed: confirm no other airline has higher passenger count." |
| "There are 5 items in the list" | "5 items confirmed from [source]. Verification needed: confirm the source lists all items and none are missing." |

## Critical Rules

1. **No superlative without exhaustiveness**: Do NOT claim "X is the highest" until you have verified there is no higher candidate.
2. **No count without completeness**: Do NOT finalize "totals 8" until you have verified completeness of the enumeration.
3. **When in doubt, qualify**: Use "appears to be among the highest" or "based on available data" when verification is incomplete.
4. **Name your sources**: Always cite the authoritative source that verified the claim.
5. **Acknowledge gaps**: If you cannot verify exhaustiveness or completeness, say so explicitly.

## Workflow Summary

```
1. Detect trigger → 2. Apply exhaustiveness/completeness check → 3. If verified: make claim with source → 4. If not verified: qualify claim or decline to make definitive statement
```
