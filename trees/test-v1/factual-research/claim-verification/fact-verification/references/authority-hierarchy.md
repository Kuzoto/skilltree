# Source Authority Hierarchy

Common claim types mapped to their primary/official sources. Use this to determine which source is most authoritative for a given claim type.

## Authority Levels (highest to lowest)

1. **Official/Regulatory filings** — SEC filings, government gazettes, official registries
2. **Organization's own publications** — Official websites, annual reports, press releases
3. **Government statistical agencies** — Census bureaus, national statistics offices
4. **Industry body publications** — Trade association reports, standards body data
5. **Peer-reviewed research** — Academic journals, systematic reviews
6. **Reputable news outlets** — Wire services (Reuters, AP), major publications
7. **Encyclopedias/aggregators** — Wikipedia,Britannica, IMDb, etc.
8. **Blogs/forums/social media** — Least authoritative

## Common Claim-Type Mappings

| Claim Type | Primary Source | Search Strategy |
|---|---|---|
| Organization membership count | Organization's official website | `site:organization.org members` |
| Company revenue/earnings | SEC EDGAR filings (for US), company investor relations | `site:sec.gov [company] 10-K` |
| Company employee count | Company annual report or SEC filing | `[company] annual report employees` |
| Country/region population | National statistics office or census bureau | `[country] official population statistics` |
| City population | Municipal government or census | `[city] government population data` |
| GDP figures | IMF, World Bank, or national treasury | `site:imf.org [country] GDP` or `site:worldbank.org` |
| Industry statistics | Industry association or regulator | `[industry] association statistics` |
| Product specifications | Manufacturer's official product page | `site:manufacturer.com [product] specs` |
| Sports records/titles | Governing body (FIFA, IOC, etc.) | `site:fifa.com` or `site:olympics.com` |
| University rankings | Ranking organization's official methodology page | `site:ranking-org.com methodology` |
| Treaty/agreement dates | UN treaty collection, government archives | `site:treaties.un.org` |
| Election results | Official election commission | `[country] election commission results` |
| Scientific constants | NIST, CODATA | `site:nist.gov [constant]` |
| Drug/medication info | FDA, EMA, or manufacturer's prescribing info | `site:fda.gov [drug]` |
| Airport/airline data | ICAO, IATA official databases | `site:iata.org` or `site:icao.int` |

## Conflict Resolution Rules

When sources disagree:

1. **Primary > Secondary**: An organization's own data beats a third-party report
2. **Official > Unofficial**: Government/regulatory data beats media summaries
3. **Recent > Stale**: 2024 data beats 2022 data from the same authority level
4. **Direct > Derived**: Raw data beats interpretations or summaries of that data
5. **Consistent > Outlier**: If 3 sources say X and 1 says Y, verify Y before trusting it

If conflict persists after applying these rules, report the range and explicitly note the discrepancy with source citations.
