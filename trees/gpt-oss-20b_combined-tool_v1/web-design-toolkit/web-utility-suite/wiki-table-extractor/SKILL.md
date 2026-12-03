---
name: wiki-table-extractor
description: >
  Low‑level tool for retrieving and querying wikitable data from Wikipedia pages.
  It fetches the page HTML via the Wikipedia REST API, selects a specified
  `<table class="wikitable">`, normalizes rows and headers, converts numeric
  suffixes (k/m) to numbers, and applies a simple declarative filter. The
  output is a JSON object that can specify `count`, `rows`, `first_row`, or
  `last_row`.
compatibility: opencode
---

**Rule**
- The agent should use the Wikipedia REST endpoint `/page/html` to download the rendered page. If the request fails, return an error JSON describing the problem.
- It then selects the table indicated by `table_index` (default 0). If the table does not exist, return an informative error.
- Headers are extracted from the first `<th>` row; cells from `<td>`. Merge cells and footnote tags are flattened to plain text.
- Numeric values ending in `k` or `m` are converted to integers (e.g., `45m` → 45000000). Strings are preserved otherwise.
- A `query` string is parsed as a lightweight `WHERE` clause (operators: `=`, `!=`, `>`, `<`, `>=`, `<=`). It is evaluated row‑by‑row; only rows that match all predicates are retained.
- The requested `output` determines the structure of the returned JSON:
  * `count` → `{ "count": <number>, "source": <url> }`
  * `rows` → `{ "rows": [ { <header>: <cell>, … }, … ], "source": … }`
  * `first_row` / `last_row` → `{ "row": {…}, "source": … }`
- If `output` is not one of the supported values, default to `count`.
- All intermediate data is stored in memory; no side‑effects.

**Examples**
1. Count private airlines with over 45 million followers:
   ```json
   {
     "count": 3,
     "source": "https://en.wikipedia.org/wiki/List_of_airlines_by_followers"
   }
   ```
   <details>
   <summary>Invocation</summary>
   ```
   wiki-table-extractor(
     page_or_title="List of airlines by followers",
     query="brand_account = false AND followers > 45m",
     output="count"
   )
   ```
   </details>

2. Get the most recent entry from a timeline table:
   ```json
   {
     "row": { "Year": "2024", "Event": "Launch of X" },
     "source": "https://en.wikipedia.org/wiki/History_of_Z"
   }
   ```
   <details>
   <summary>Invocation</summary>
   ```
   wiki-table-extractor(
     page_or_title="History of Z",
     output="last_row"
   )
   ```
   </details>
