# Data folder

| Folder / file | Contents | Written by |
|---|---|---|
| `raw/` | Source data exactly as downloaded (never edited by hand) | ingest stages, analyst exports |
| `raw/exports/` | Screener "Export to Excel" workbooks, named `<ID>_<YYYYMMDD>.xlsx`. A new file here triggers the results workflow. | Analyst |
| `processed/` | Clean panels, indicators, CDPS, narratives, alerts, `refresh_log.csv`, `freshness.json` | pipeline |
| `history/` | Dated CDPS snapshots `cdps_<YYYY-MM-DD>.csv` (what was known on each date; used for trend and back-test) | score stage |
| `events.csv` | Material events register: ratings, regulatory actions, monetisations, results with one-offs | analyst + weekly scan |

**Units:** Rs crore, fiscal year ending March (FY26 = Apr-2025 to Mar-2026), consolidated unless stated.

**Traceability:** every number used in the report or dashboard must appear in the Source Log of the Data & Calculation Workbook with URL, access date, document and page.

**Data notice:** data comes from public sources (exchange filings, annual reports, rating-agency releases, Screener.in, Yahoo Finance) and is used for academic, non-commercial analysis. Respect each source's terms; where automated access is not permitted, use manual exports.

`events.csv` was seeded on 3-Dec-2026 with events verified during Phase 1 research; rows marked `partial` must be confirmed against the primary source in Tracker step 2.7.
