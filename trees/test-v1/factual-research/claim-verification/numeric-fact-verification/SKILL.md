---
name: numeric-fact-verification
description: Systematic workflow to verify single numeric answers using multi‑source web searches and authority ranking.
compatibility: opencode
---

**Rule**: When a question requires a single numeric answer, follow this verification workflow before responding.

1. **Generate queries** – create 2–3 search strings covering official data, recent news, and encyclopedic summaries.
2. **Search** – run `websearch` (fallback `webfetch`) for each query, up to 10 results.
3. **Extract candidates** – pull any numeric value that directly answers the question, keeping the surrounding sentence for context.
4. **Rank sources** – prefer (a) official government/organization PDFs, (b) reputable news < 2 years old, (c) encyclopedia entries; also consider recency.
5. **Cross‑check** – if multiple sources agree, accept the value. If they differ, select the highest‑ranked source; if conflict remains, report the most recent authoritative figure and note uncertainty.
6. **Validate units & scope** – ensure units and geographic/temporal scope match the question.
7. **Compose output** – return `final_number`, an ordered `source_list` (URL, authority, date), and a brief `justification` describing the reasoning.

**Example 1**
```
Question: How many moons does Mars have?
Generated queries → "Mars moons count official", "Mars moons number NASA", "Mars moons Wikipedia"
Sources: NASA fact sheet (2024) – 2, Wikipedia (2024) – 2
Result: final_number = 2; source_list = [NASA (official, 2024), Wikipedia (encyclopedia, 2024)]; justification = Both authoritative sources agree on 2 moons.
```

**Example 2**
```
Question: In what year did the deadliest Atlantic hurricane occur?
Queries → "deadliest Atlantic hurricane year", "Atlantic hurricane record NOAA", "deadliest hurricane Wikipedia"
Sources: NOAA report (2023) – 2005, Wikipedia (2024) – 2005, news article (2022) – 2005
Result: final_number = 2005; source_list = [NOAA (official, 2023), Wikipedia (encyclopedia, 2024), News (reputable, 2022)]; justification = All sources converge on 2005, with NOAA being the highest authority.
```

**Example 3**
```
Question: How many countries are members of the United Nations?
Queries → "UN member count 2024", "United Nations members official", "UN countries list"
Sources: UN website (2024) – 193, news article (2023) – 193, encyclopedia (2024) – 193
Result: final_number = 193; source_list = [UN website (official, 2024), news (reputable, 2023), encyclopedia (2024)]; justification = Official UN count matches other reputable sources.
```
