---
name: research-completion-checker
description: Ensures agents exhaust all available research avenues before concluding information is unavailable. Use when an agent is about to give up on a search (phrases like "unable to find", "could not locate", "limited results", "no definitive information found") or when a research task appears to be ending prematurely. Triggers on any research-related conclusion to verify comprehensive investigation was performed.
---

# Research Completion Checker

Before concluding that information cannot be found, verify the research is truly complete.

## Premature Abandonment Patterns

Stop and re-evaluate when you catch yourself writing:
- "Unable to find...", "Could not locate...", "Cannot find..."
- "Limited results", "No definitive information", "Insufficient data"
- "The answer is not available", "Information does not exist"
- "After searching extensively" (when only 1-2 approaches tried)

## Research Completion Checklist

Before concluding information is unavailable, confirm ALL of the following:

### 1. Alternative Search Terms Attempted
- Synonyms and related terms for key concepts
- Different word order or phrasing
- Broader/narrower versions of the query
- Acronyms expanded and vice versa

### 2. Multiple Search APIs/Sources Used
- web_search with different query formulations
- web_fetch for specific URLs discovered
- code_search or grep if applicable
- Any domain-specific databases or APIs

### 3. Knowledge Base / Context Check
- Review conversation history for relevant prior context
- Check if question references something explained earlier
- Consider if the information might be in a previously read file

### 4. Query Refinement Tried
- Boolean operators (AND, OR, NOT)
- Quoted exact phrases
- Site-specific searches
- Date range filters if relevant

## Minimum Search Requirement

**At minimum, 3 distinct search approaches must be attempted before concluding information is unavailable.**

A "distinct approach" means one of:
1. Different search query (synonyms, reformulation)
2. Different search tool/API
3. Different information source type
4. Direct access to discovered relevant URLs

## Output Format

After completing research, output:

```
## Research Completion Assessment

research_complete: [true/false]

searches_attempted: [count]

approaches_tried:
- [approach 1 description]
- [approach 2 description]
- [approach 3 description]

remaining_strategies: [if incomplete, list untried approaches]
```

## When research_complete = false

If you have NOT exhausted all approaches:
1. Stop concluding information is unavailable
2. Try remaining strategies listed
3. Continue researching until at least 3 distinct approaches are exhausted

Only when all reasonable approaches are exhausted should you conclude the information is not findable with current resources.
