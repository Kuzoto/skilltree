---
name: quantitative-verification
description: Methodologies for verifying numerical and factual answers. Use when tasks involve date/time calculations, finding extremes (biggest, smallest, first, last, most, least), numerical comparisons, or fact verification in bounded domains. Prevents common errors like off-by-one mistakes, incomplete searches, and calculation ambiguities.
---

# Quantitative Verification

Provides methodologies to verify numerical and factual answers before finalizing responses.

## Verification Workflow

Before providing a numerical or factual answer, identify the question type and apply the relevant methodology:

1. **Date/Time Calculations** → Use exclusive counting convention
2. **Extremum Searches** → Enumerate all candidates systematically
3. **Numerical Answers** → Apply sanity checks and recalculate
4. **Factual Claims** → Verify with multiple sources when possible

## Temporal Scope Clarification

When questions involve superlatives (highest, most, best, worst, first, last) without explicit time bounds, clarify whether to search recent data or all-time historical records.

### Default Rules

**For superlatives without time qualifiers:**
- "Highest/most/best/worst ever" → Search all-time (entire historical record)
- "Highest in recent years" → Search recent data only
- "Highest" (no qualifier) → **Default to all-time** unless context clearly indicates recent

**For bounded time periods:**
- "Since YEAR" → Search from YEAR to present
- "During YEAR-YEAR" → Search only within specified range
- "In the 2020s" → Search 2020-2029

### Example

**Question**: "Which year recorded the highest number of measles cases worldwide?"
- No time qualifier provided
- Default to all-time search
- Search both recent WHO data AND historical records (e.g., pre-vaccine era)
- Don't restrict to "recent years" without justification

### Verification Checklist

- [ ] Identified whether question has explicit time bounds
- [ ] For superlatives without time bounds, defaulted to all-time search
- [ ] Searched both recent and historical data sources
- [ ] Did not arbitrarily restrict search to recent years

## Date/Time Calculations

### Standard Convention

**"Days between X and Y"** means exclusive counting unless explicitly stated otherwise.

- Count from the day after X to the day before Y
- Do NOT count X or Y as full days in the span
- Formula: If X happens on date A and ends on date B, count days in the open interval (A, B)

### Example

"Days between May 5, 2016 and July 12, 2016":
- Start: May 6, 2016 (day after May 5)
- End: July 11, 2016 (day before July 12)
- Count: May has 31 days, so May 6-31 = 26 days, June = 30 days, July 1-11 = 11 days
- Total: 26 + 30 + 11 = 67 days

### Verification Checklist

- [ ] Confirmed whether counting should be inclusive or exclusive
- [ ] Manually counted at least one month to validate the calculation
- [ ] Checked for timezone issues if times are involved
- [ ] Verified the calculation using an alternative method

## Exhaustive Search in Bounded Domains

### Methodology

When asked "the X during period Y", systematically enumerate ALL candidates before concluding.

**Template workflow:**
1. Identify the bounded domain (e.g., years 2000-2009, items in a list)
2. Create an explicit enumeration of all candidates
3. Check each candidate systematically
4. Verify the extreme value is actually the maximum/minimum

### Example

"Deadliest typhoon in the Philippines during 2000-2009":
1. Domain: years 2000, 2001, 2002, 2003, 2004, 2005, 2006, 2007, 2008, 2009
2. For each year, identify typhoons and death tolls
3. Do NOT stop at the first plausible high number
4. Compare all candidates to find the actual maximum

### Verification Checklist

- [ ] Created explicit list of all items in the bounded domain
- [ ] Checked each item systematically (not just a few)
- [ ] Did not stop at the first plausible answer
- [ ] Confirmed the answer is actually the extreme value (not just one of many)
- [ ] **For "how many" questions**: Verified the enumeration is complete
  - If counting instances, cross-checked with alternative search strategies
  - If sources disagree on count, sought authoritative source for complete list
  - Avoided hedging with "at least X" when a specific count is requested
  - If enumeration is incomplete, acknowledged uncertainty rather than guessing

## Numerical Answer Verification

### Sanity Checks

Before finalizing any numerical answer:

1. **Reasonableness test**: Does the magnitude make sense?
2. **Alternative calculation**: Can this be computed another way?
3. **Unit check**: Are units consistent throughout?
4. **Boundary check**: Are edge cases handled correctly?

### Example

If calculating "percentage increase from 100 to 150":
- Primary: (150 - 100) / 100 = 50%
- Alternative: 150/100 - 1 = 0.5 = 50%
- Sanity: 50% of 100 is 50, and 100 + 50 = 150 ✓

### Plausibility Checking for Web-Sourced Data

When web searches return factual claims, apply plausibility checks before accepting them.

**Red flags for extraordinary claims:**
1. **Record-breaking values**: Would this be a historical record? (e.g., highest score ever, most deaths, etc.)
2. **Outliers**: Is this value dramatically different from typical values?
3. **Implausible precision**: Are round numbers suspiciously precise? (e.g., "exactly 83.0 points")

**Verification workflow:**
1. Identify if the claim would be extraordinary/record-breaking in its domain
2. If yes, seek corroboration from multiple authoritative sources
3. Apply domain knowledge:
   - NBA: All-time scoring record is 100 points → 83 points would be 2nd-highest ever
   - Disease outbreaks: Pre-vaccine era often had higher cases than modern era
   - Population: Claims about "most populous" should account for historical data
4. If you cannot corroborate an extraordinary claim, flag uncertainty or exclude it

**Example:**

Claim: "Bam Adebayo scored 83 points in the 2025-26 season"
- Check: 83 points would be 2nd-highest NBA game ever (record is 100 by Wilt Chamberlain)
- This is extraordinary → requires multiple authoritative sources
- If only one source reports it, treat as unverified

**Checklist:**
- [ ] Identified whether any claims are extraordinary/record-breaking
- [ ] For extraordinary claims, sought corroboration from multiple authoritative sources
- [ ] Applied domain knowledge to assess plausibility
- [ ] Flagged or excluded unverified extraordinary claims

## When to Apply This Skill

Apply these methodologies proactively when:
- Calculating time spans, durations, or ages
- Finding extremes: biggest, smallest, first, last, most, least
- Answering "how many" questions
- Providing specific numerical values
- Making factual claims about bounded sets

## Common Pitfalls

- **Off-by-one errors**: Inclusive vs exclusive counting
- **Incomplete searches**: Stopping at first plausible answer
- **Calculation ambiguity**: Not clarifying the counting method
- **Timezone confusion**: Not accounting for time zone differences
- **Premature conclusions**: Not verifying the extreme value is actually extreme
