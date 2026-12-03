# Changelog

## 0.3.0 — 3 Dec 2026 (Phase 3: data preparation)
- `pipeline/clean.py` implemented: annual, half-year, quarterly and validation panels; 606 integrity checks (540 pass, 46 explained with a numeric bridge or definition, 20 informational, 0 unexplained); cleaning log with 13 rules.
- New raw detail in `data/raw/detail/`: S&P standardised balance sheets and cash flows FY22–FY26 (5 companies) and 13 NSE iXBRL filings (FY26 audited, Sep-26 half-year).
- EPC adjustments: contract assets in receivables, non-current (HAM annuity) receivables separated, exceptional items split from other income, leases in net debt, finance cost on the filed-results basis.
- KEC pledge closed (0%); 3 events added (DBL H1 cash outflow, Ashoka Q2 exceptional loss, PNC arbitration award); source log 146 entries.
- `tests/test_clean.py` adds 10 tests (37 total).

## 0.2.1 — 3 Dec 2026 (go-live fixes)
- `pipeline/llm.py`: Gemini default model moved from the retired `gemini-2.0-flash` to `gemini-3.8-flash` (override with `LLM_MODEL`).
- `SETUP.md`: GitHub Desktop route, note that the zip carries the full git history.

## 0.2.0 — 3 Dec 2026 (Phase 2: data collection)
- `pipeline/ingest_screener.py` implemented: parses Screener page dumps and Excel exports into `data/processed/fundamentals_long.csv`, wide views and a balance-sheet check (65/65 pass).
- Raw data for 5 companies (12 years, 13 quarters, 12 shareholding quarters) in `data/raw/screener/`.
- Registers: `ratings_history.csv` (31), `pledge.csv` (33), `audit_disclosures.csv` (7), `halfyear_DBL.csv`, `market_snapshot.csv`, `contingent_liabilities.csv` (open conflict).
- `data/events.csv` expanded to 34 verified events; validation set verified (`validation_events.csv`, 8 annual files, `config/universe.yaml`).
- `data/source_log.csv` (125 entries) and completed `docs/data_dictionary.md`.
- `pipeline/ingest_events.py` validates all registers; `tests/test_data.py` adds 9 data-integrity tests (27 total).

## 0.1.0 — 3 Dec 2026 (Phase 0)
- Repository scaffold: pipeline package, Streamlit app shell, configuration, tests, workflows.
- CDPS design encoded in `config/` (28 indicators, weights, convergence, knock-outs, bands, decision matrix, covenants).
- Implemented: scoring engine, reliability guard core, market ingestion with retries, refresh orchestrator, alerts stage.
- `data/events.csv` seeded with events verified in Phase 1 research.
- Workflows: daily, weekly and results refresh; CI with lint, tests and an offline smoke run.
