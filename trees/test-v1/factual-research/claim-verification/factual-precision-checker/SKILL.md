---
name: factual-precision-checker
description: Verifies numerical and factual claims before finalizing answers. Use when responding with numbers, statistics, counts, approximate figures (e.g., "over X", "around Y"), or definitive factual claims. Triggers on any answer containing quantitative information that should be verified against authoritative sources.
---

# Factual Precision Checker

## Overview

Before finalizing any answer containing numbers, statistics, or factual claims, perform verification to ensure precision and accuracy.

## Verification Workflow

When preparing an answer with numerical or factual content:

### Step 1: Identify Claim Type

| Claim Type | Example | Action Required |
|------------|---------|-----------------|
| Approximate | "over 360 airlines" | Must find exact number |
| Vague quantity | "millions of followers" | Requires real-time lookup |
| Specific number | "370 airlines" | Verify via authoritative source |
| Time-sensitive fact | follower counts, membership numbers | Check data freshness |
| Definitive claim | company names, statistics | Confirm accuracy |
| Specific year/date | \"2006\", \"November 2023\" | Verify via authoritative source; do not answer from memory alone |

### Step 2: Apply Verification Rules

**If using approximate language ("over X", "around Y", "approximately Z"):**
- Flag as needing exact verification
- Do not finalize until exact figure is found
- If exact figure unavailable, qualify with uncertainty

**If providing a specific number:**
- Cite the authoritative source
- If source is unknown or uncertain, indicate this explicitly

**If fact is time-sensitive:**
- Check if data could be outdated
- Indicate data freshness ("as of [date]")
- If real-time data unavailable, note the limitation

**If answering definitively (e.g., company names, official titles, specific years or dates):**
- Verify against authoritative source
- Do not guess even if plausible

### Step 3: Response Formatting

**Verified answer format:**
```
[Exact figure] ([source], [date if applicable])
```

**Unverified/uncertain answer format:**
```
[Qualified claim] (exact figure unavailable; verify against authoritative source)
```

**Time-sensitive answer format:**
```
[Claim] (as of [date]; current data may vary)
```

## Phase 6: Negative Answer Validation

When about to conclude that specific data **does not exist**, **is not published**, or **cannot be found**:

**Prompt with these four questions:**

1. **Are you certain no authoritative source contains this?**
   - Double-check official databases, statistical agencies, and regulatory bodies
   - Consider whether the data might exist under a different name or classification

2. **Did you check related metrics or aggregate data that might contain this figure?**
   - Look forparent categories, supersets, or complementary datasets
   - Aggregate figures often contain the specific data point as a component

3. **Could the answer be embedded in a broader statistic?**
   - Example: 2G coverage might equal 'those without 3G coverage' = 4%
   - Or: 'those with no cellular service' = 2%
   - Derive specific figures from broader statistics when appropriate

4. **Consider checking secondary authoritative sources beyond the primary organization.**
   - International bodies (ITU, World Bank, WHO) may publish data not in national sources
   - Academic research, industry reports, and archived data may contain missing figures

**For 'does not exist' conclusions specifically:**
- State explicitly which sources were checked
- Explain why those sources were deemed authoritative for determining absence
- Do not conclude non-existence without checking at least 2-3 authoritative sources
- If data could exist but was not found, use: **found no authoritative source** rather than **does not exist**

## Common Failure Patterns

| Avoid | Correct |
|-------|---------|
| "over 360 airlines" | "370 airlines" with source |
| "millions of followers" | "[X] followers (as of [date])" or flag as requiring real-time lookup |
| Guessing official names | Confirm via authoritative source or state uncertainty |
| Stating outdated statistics | Indicate \"as of [date]\" or verify freshness |
| \"2006\" (from memory) | \"2006 (source: [authoritative source])\" or verify current data |

## Examples

**Scenario 1: Follower count question**
- User asks about GOV.UK Twitter followers
- Avoid: "GOV.UK has millions of followers"
- Correct: "GOV.UK has approximately [X] followers (as of [date]; verify current count via official source)"

**Scenario 2: Airline count question**
- User asks how many airlines operate in a region
- Avoid: "Over 360 airlines"
- Correct: "370 airlines (source: [authoritative source])"

**Scenario 3: Official body question**
- User asks which organization is responsible
- Avoid: "That would be GOV.UK"
- Correct: "The Office of the Prime Minister of India is responsible (source: [authoritative source])" or "I need to verify the exact organization; my knowledge may not be current"
