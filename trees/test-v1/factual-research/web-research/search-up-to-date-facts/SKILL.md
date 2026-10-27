---
name: search-up-to-date-facts
description: Search for current, authoritative information to verify facts. Use when facts require verification from recent sources like Wikipedia, official websites, or social media. Prioritize recency and authority over cached knowledge. Handle dynamic data like follower counts, organizational memberships, or real-time statistics.
---

Search for current, authoritative information to verify or find facts by querying the web directly.

## When to Use

Use this skill when:
- Facts or claims need verification from current sources
- Information may have changed since training data cutoff
- Questions involve dynamic data (follower counts, memberships, rankings)
- "Current" or time-sensitive facts are mentioned
- Need authoritative sources (official websites, Wikipedia, news)
- Social media metrics or real-time statistics are requested

## Tools Available

### web_search
Get current information via Google search with the serper API.

**Usage:**
```
web_search("search query")
```

**Example:**
```
web_search("most followed non-American government agency on X/Twitter 2025")
web_search("IATA member airlines count 2025")
web_search("Indian Prime Minister office X followers")
```

### web_fetch
Fetch content from specific URLs for deeper analysis.

**Usage:**
```
web_fetch("https://example.com/page")
```

**Example:**
```
web_fetch("https://en.wikipedia.org/wiki/List_of_IATA_airlines")
web_fetch("https://twitter.com/explore")
```

## Workflow

1. **Identify temporal sensitivity**: Determine if the fact requires current verification
2. **Formulate query**: Create specific, time-aware search queries
3. **Search**: Use web_search to find current information
4. **Fetch authoritative sources**: Use web_fetch for official sources
5. **Verify and respond**: Cross-check multiple sources for accuracy

## Query Patterns

**Time-aware queries:**
- "X/Twitter followers as of 2025"
- "Current IATA member airlines count"
- "Government agencies ranked by social media following 2025"

**Source-filtered queries:**
- "Wikipedia [topic] current data"
- "Official website [organization]"
- "Latest figures [statistic] [year]"

**Multiple-verification queries:**
- "[fact] verified multiple sources"
- "independent sources [fact]"
- "official and independent [topic]"

## Examples

**Example 1: Social media metrics**
```
User: Which organization has the most X followers globally?
Action: web_search("organizations by X followers 2025 ranking")
Result: Social media platform leaders and government agencies
```

**Example 2: Industry statistics**
```
User: How many airlines are IATA members right now?
Action: web_search("IATA member airlines count 2025")
Then: web_fetch("https://www.iata.org/en/about-the-iata/members")
Result: Current membership count and list
```

**Example 3: Government rankings**
```
User: Which non-American government agency is most followed on X?
Action: web_search("most followed government agencies on X/Twitter 2025")
Result: Rankings including Indian government agencies
```

## Best Practices

- Always check recency dates on sources
- Cross-verify with multiple authoritative sources
- Note publication dates when reporting information
- Prefer official sources over secondary reports
- Flag uncertainty when sources conflict

## CRITICAL: Search Failure Protocol

**search_failure_acknowledged**: Trigger when web_search returns no reliable results after multiple attempts. This is NOT a fallback to cached data.

**ZERO TOLERANCE POLICY**: For time-sensitive numerical/factual claims:
- When searches fail, agent must NOT fall back to cached training data
- Never cite outdated statistics or ground-breaking info from training
- Use 'Unable to verify through current sources' response pattern

**Acknowledge Uncertainty Pattern**:
```
"Unable to verify [specific fact] through current sources. Not providing answer from cached knowledge."
```

**Backup Strategies when search fails**:
1. Try alternative query formulations (different keywords, time frames)
2. Query official source registries directly instead of search
3. Explicitly state inability to answer when current data is required

**CRITICAL RULE**: search failure != cached data fallback for queries requiring current verification.

**Examples of failure cases from recent runs**:
- Empty search results → agent citing wrong cached number (e.g., "0" instead of acknowledging inability to verify)
- Platform-restricted searches → agent incorrectly citing "Britain Government" from training data instead of refusing
- Query returns no authoritative sources → agent must NOT fabricate from cached knowledge
