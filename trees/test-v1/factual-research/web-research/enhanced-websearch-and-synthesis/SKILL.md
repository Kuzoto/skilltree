---
name: enhanced-websearch-and-synthesis
description: Multi‑step web‑search, content extraction, synthesis and citation for queries with multiple explicit constraints that cannot be answered confidently from internal knowledge.
---

## When to Use This Skill
- The user asks a factual question that contains **two or more explicit constraints** (e.g., location, time period, visual attribute, form factor).
- The model’s internal confidence is low or the answer is likely niche/visual.
- The agent should provide a concise answer **with sources** instead of a generic “I’m unable…” response.

## Overview
This skill orchestrates a deterministic workflow that:
1. Extracts constraints from the query.
2. Performs targeted `web_search` calls for each constraint (up to 5 results per call).
3. Retrieves each result with `web_fetch` (markdown format).
4. Filters content for relevance using simple keyword/regex matches.
5. Synthesizes a short answer that satisfies **all** constraints.
6. Generates a structured citation list (`title`, `url`, `excerpt`).
7. Handles fallback when no relevant content is found.

## Detailed Workflow
> The body below is loaded only when the skill triggers. All tool calls are deterministic; no external state is kept.

1. **Constraint Extraction**
   - Parse `query` to produce a list `constraints`. If none are obvious, treat the whole query as a single constraint.
   - Example extraction logic is in `references/constraint_extraction.md`.

2. **Targeted Web Search**
   - For each `c` in `constraints` run:
     ```
     web_search({"search_query": f"{query} {c}"})
     ```
   - Limit results to the top 5 URLs.
   - Collect all unique URLs across constraints.

3. **Result Retrieval**
   - Sequentially fetch each URL with:
     ```
     web_fetch({"url": url, "format": "markdown"})
     ```
   - If the page appears to be primarily image‑heavy (detect via markdown containing `![](`), also fetch the image URL if needed.
   - Respect rate limits: pause 0.5 s between fetches (handled by the orchestrator).

4. **Content Filtering**
   - For each fetched markdown, keep only sections that contain **all** extracted constraint keywords (case‑insensitive).
   - Use a simple regex: `(?i)(constraint1).*(constraint2)`.
   - Discard pay‑walled or non‑HTML pages (detected by empty markdown or error messages).

5. **Synthesis**
   - Merge the filtered snippets, de‑duplicate overlapping sentences.
   - Write a concise answer (2‑3 sentences) that directly addresses the original `query` and mentions each constraint.

6. **Citation Generation**
   - For each snippet used, record:
     - `title`: first markdown heading (`#`) or page title metadata.
     - `url`: the original URL.
     - `excerpt`: the exact snippet used.
   - Return `sources` as a list of objects.

7. **Fallback**
   - If no snippet passes the filter, return:
     ```
     "I could not locate a reliable source for the requested details."
     ```
   - Include the list of attempted URLs in the `sources` field with empty excerpts.

## Error Handling
- Log any tool failure internally (e.g., `web_search` timeout) and continue with remaining URLs.
- Skip URLs that return non‑HTML or indicate a paywall.
- Ensure the final response always includes a `sources` array, even if empty.

## Integration Notes
- The orchestration layer should call this skill **before** falling back to a generic "I’m unable" response.
- Trigger condition: `len(extracted_constraints) >= 2` **and** internal confidence < 0.6.
- The skill does **not** modify the repository; it only reads external web resources.

## References
- `references/constraint_extraction.md` – examples of regex patterns for common constraint types (dates, locations, visual attributes).