---
name: factual-precision-patterns
description: Detect exact entity/number/factual questions requiring precise matching (not dimensional reasoning), handle temporal qualifiers, apply authority source hierarchy, validate answer precision match
compatibility: opencode
---

# Factual Precision Patterns

## Purpose

Teach the agent to identify when questions require EXACT entity/number matching (not dimensional or explanatory answers). This skill transforms reasoning patterns for factual questions across all domains.

## Early Detection: Exact-Entity/Number Question Triggers

**KEY TRIGGERS for EXACT MODE:**

| Trigger Pattern | Meaning | Action |
|-----------------|---------|--------|
| `who/what/which` + specific noun | Entity identification required | Switch to exact matching |
| `most recent` + entity name | Temporal qualifier event | Map temporal direction |
| `specific numerical target` | Precise number expected | Reject ranges/estimates |
| `the record holder/owner` | Definite singular entity | Find single authoritative source |
| `latest/as of` + date | Epoch-bound question | Use timestamp hierarchy |

**For exact mode:**
- Discard dimensional/explanatory reasoning
- Exclude non-target associated entities
- Favor single precise answer
- Answer must directly provide exact entity/number

**For explanatory mode (NOT exact):**
- Dimensional analysis acceptable
- Context and range acceptable
- Multiple-factor answers acceptable

## Temporal Qualifier Mapping Patterns

### "Most Recent" Interpretation Patterns

Distinguish these critical variations:

**Pattern A: "Most recent X to lose Y"**
- Subject that most recently underwent the loss event
- Timeline: Event date = reference point
- Answer: Entity that lost Y most recently (not current Y holder)
- Example: "Most recent coaster to lose tallest record" → the coaster whose closure event ended the record

**Pattern B: "Current Z holder/owner"**
- Present state, ignore historical context
- Timeline: NOW = reference point
- Answer: Current status holder (not history of who held it)
- Example: "Current tallest coaster" → still-standing tallest (not most recent tallest)

**Pattern C: "Most recent as of [date]"**
- Status at specific point in time (epoch boundary)
- Timeline: Cut-off date = reference
- Answer: Most recent event occurring at/before given date

### Temporal Direction Mismatches (Common Traps)

```
"Most recent losing record holder" 
  ≠ "Current record holder" 
  ≠ "Most recent holder"
  
"Most recent record transfer" 
  ≠ "Current title holder" 
  ≠ "Event date"
  
"Most recent to close" 
  ≠ "Still-standing tallest"
  
"Annual 2023 bankruptcy count" 
  ≠ "Latest bankruptcy event date"
```

### Temporal Authority Priority

When multiple time-based conflicts exist:

**Hierarchy:**
1. Annual snapshots (year-end aggregates) > Subsection events
2. Epoch-bound cutoffs > Running events
3. Official registries > Recordings > Analysis

## Authority Source Hierarchy for Factual Claims

**Source Priority (highest → lowest):**

| Rank | Source Type | When to Use | Why |
|------|-------------|-------------|-----|
| 1 | Official annual fields / Registry | Annual data, definitive facts | Overrides subsection updates |
| 2 | Official press releases | Company statements, official events | Primary source, no interpretation |
| 3 | Wire services (AP, Reuters) | Breaking news, verified events | Professional verification |
| 4 | Major news outlets (CNN, NYT) | Reputable reporting | Credible secondary source |
| 5 | Watchtower / Community aggregators | Data trends, patterns | Community-verified, not official |
| 6 | Secondary analysis | Context, comparisons | Interpretation only |

**Why the hierarchy matters:**
- Annual registry is authoritative even if old
- Subsection event may be superseded by annual correction
- News reports may contain misinterpretations
- Fan/community sites aggregate but don't verify

## Trap Detection Patterns

### Trap 1: "Associated but not Target" Confusion

**Pattern:** Information listed in same context but not the subject

| Scenario | Trap | Solution |
|----------|------|----------|
| Herbicide station near coasters | Adjacent = listed with coasters | Check entity column/header |
| Airline damage in subsection | Damage ≠ Airline itself | Find primary subject noun |
| Platform creator column | Creator ≠ Platform | Parse: "By [X]" not "[X] platform" |
| Date of record | Event date ≠ Entity name | Extract date, not entity |

### Trap 2: Historical Context Substitution

**Pattern:** Answer provides explanation instead of entity

| Mistake | Correction |
|---------|------------|
| "The record was held by..." (describing) | "The record holder is..." (naming) |
| "In 2024, it closed..." (telling event) | "Kingda Ka closed in 2024" (naming entity) |
| "Previously held by multiple..." (listing) | "Most recently held by Top Thrill 2" (single) |

### Trap 3: Dimensional Over-Justification

**Pattern:** Explanations when facts expected

| Question Type | Bad Response | Good Response |
|---------------|--------------|---------------|
| "What percentage?" | "Approximately 60% based on regional distribution..." | "30%" |
| "Who won?" | "They won because they had better strategy..." | "Team X" |
| "What number?" | "Between 10 and 20, approximately 15..." | "15" |

### Trap 4: Temporal Scope Overreach

**Pattern:** Crossing temporal boundaries

```
Incorrect: Using 2024 trend data for 2023 annual answer
Correct: Annual cycle data → use 2023 registry
```

```
Incorrect: Using fall snapshot for annual figure
Correct: Annual field > Fall snapshot
```

## Pre-Output Precision Validation Checklist

Before stating final answer, verify ALL:

1. **[Exact Entity/Number Check]**
   - Does answer directly provide exact entity/number/date?
   - Is the answer format matching the question requirement?

2. **[Precision Matching Check]**
   - Question expects name → Answer is name (not properties)
   - Question expects number → Answer is number (not explanations)
   - Question expects single → Answer is singular (not list/range)

3. **[Exclusion Check]**
   - Did I exclude associated-but-not-target entities?
   - Did I exclude historical context when current needed?

4. **[Temporal Direction Check]**
   - Temporals interpreted correctly? ("losing" ≠ "holding")
   - Direction matches (backward for "most recent X to Y")?

5. **[Source Authority Check]**
   - Used highest-authoritative source available?
   - Annual registry preferred over subsection detail?

**If ANY check fails → Re-verify answer type and source hierarchy.**

---

## Core Reasoning Flow

**Step 1:** Detect exact-entity/number triggers
- What trigger pattern is present?
- → Exact mode OR general reasoning?

**Step 2:** Map temporal qualifiers (if applicable)
- Most recent to X? → Find event entity
- Current holder? → Find status entity
- Annual? → Use official registry

**Step 3:** Identify authoritative source
- Priority hierarchy applied?
- Annual > Subsection, Official > Analysis

**Step 4:** Detect traps
- Associated but not target?
- Historical explanation instead of entity?
- Dimensional justification instead of fact?

**Step 5:** Pre-output validation
- All 5 checklist items pass?
- → Final answer

---

## Examples

### Example 1: Roller Coaster Record Loss

**Question:** "What was the world's tallest operating roller coaster as of December 31, 2024?"

**Trigger detection:** "World's tallest" + entity name = EXACT MODE

**Temporal mapping:**
- "As of December 31, 2024" = epoch boundary
- Kingda Ka closed Nov 2024 → Not "operating" at cutoff
- Current tallest after closure = Top Thrill 2

**Source hierarchy:**
- Annual registry for 2024 data
- Verifies Top Thrill 2 status

**Trap check:**
- NOT "Most recent to lose" → avoid misreading
- Single answer, not list

**Final answer:** "Top Thrill 2"

### Example 2: Airline Bankruptcy Timeline

**Question:** "What was the last airline that filed for Chapter 7 bankruptcy in the United States before 2020?"

**Trigger detection:** "Last airline" + "Chapter 7" = EXACT MODE

**Temporal mapping:**
- "Before 2020" → Upper boundary, exclusive
- "Last" means most recent preceding 2020
- Need to find event sequence, not current status

**Source hierarchy:**
- Check annual bankruptcy registry (covers 2020 cutoff)
- Secondary sources for pre-annual years
- Wire service for verification

**Trap check:**
- Subsection airline damage events ≠ Bankruptcy records
- "Last" means most recent, not current

**Final answer:** Identified from annual bankruptcy registry

### Example 3: Instagram Content Percentage

**Question:** "What percentage of the top 50 fitness influencers by engagement rate are US-based?"

**Trigger detection:** "What percentage" + precise count = EXACT MODE

**Temporal mapping:**
- Implicit current rank
- Snapshot at latest available data

**Source hierarchy:**
- Official ranking list
- Count exact numbers from reliable source
- Convert to percentage

**Trap check:**
- Answer must be single percentage
- NOT "ranging from 18-38%, approximately 30%"
- NOT "Depends on the month"

**Final answer:** "30%"
