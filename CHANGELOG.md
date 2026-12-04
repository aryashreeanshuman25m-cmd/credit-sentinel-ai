# Changelog

## 0.6.0 — 4 Dec 2026 (Phases 6-7: dashboard, automation, decisions)
### Added
- Dashboard rebuilt (Tracker 6.2-6.5): Credit Cockpit with a ten-second verdict line, CDPS gauge, trajectory,
  action chip, pillars, verified AI insights, CDPS trend with event markers, top red flags, investigate-next
  list and alert panel; deep-dive pages for earnings quality, cash flow, leverage and peers; Decision Desk with
  covenant tests against current values, monitoring triggers, a what-if simulator and a Word credit memo;
  Methodology page with method, sources, validation, AI reliability, checks, refresh log and model card.
- `pipeline/charts.py` and `pipeline/exhibits.py`: one set of matplotlib exhibits for the live pages and the
  static snapshot. `pipeline/decision.py` (what-if, covenant tests, monitoring, memo .docx). `pipeline/peers.py`
  (risk archetypes, portfolio stance, differentiators). `pipeline/snapshot.py` writes `docs/snapshot/index.html`.
- Alerts (6.7) rewritten: rebuilt from all history snapshots on each run (no duplicates); rules BAND, MOVE (5+
  points either way), KO (new knock-out), QTR (+5 points over 90+ days); new alerts open a GitHub issue.
- Workflows (6.6): `issues: write`, credential scan of `data/` and `docs/snapshot/`, commit retries, issue on
  failure, IST dates in commit messages; weekly and results modes rebuild the snapshot.
- Template narrative now lists "investigate next" items with the evidence to request.
- Prompts P18-P22. Tests: `tests/test_dashboard.py` (every page for every borrower through a strict Streamlit
  stand-in; Streamlit AppTest in CI), `tests/test_phase6.py`. 94 tests locally (+7 AppTest in CI).
### Fixed (6.9 defect log)
- D1 MK1 was blank for every borrower: the latest Yahoo row had no close. Blank closes are now dropped.
- D2 Dated outputs used the runner's UTC date, so a 03:30 IST run was stamped with the previous day and a
  snapshot written on another machine could sort as "latest". All dates now use IST; future-dated snapshots
  are removed before scoring and ignored by alerts.
- D3 When the live LLM call failed (Gemini 403), the memo fell back to the template instead of the stored,
  guard-checked run. It now falls back to stored runs first.
- D4 KEC promoter pledge (Sep-2026) was missing; filled as 0% from shareholding sources (partial verification).
- D5 Dashboard used `use_container_width`, which current Streamlit releases deprecate; removed everywhere.
- D6 The rating covenant test treated "stable, reaffirmed" (rubric 20) as a breach; threshold set at 20.
- D7 What-if ignored the pledge knock-out; a simulated pledge above 50% now applies KO6.
- `matplotlib` added to requirements; unused `plotly` removed.

## 0.5.1 — 2026-12-04
### Fixed
- refresh-results push was blocked by GitHub secret scanning: a failed Gemini call raised a
  `requests` error whose message held the request URL with `?key=...`, and the memo stage wrote it
  to `data/processed/a5_guard.csv`. The key never reached GitHub (the push was refused).
- `pipeline/llm.py`: Gemini key now sent in the `x-goog-api-key` header, not the URL; failed calls
  raise `LLMError` with the HTTP status and Google's message only; new `redact()` strips API keys.
- `redact()` applied to the A5 guard log, `guard.log()`, stage errors and `refresh_log.csv`.
- All three refresh workflows scan `data/` for credential patterns before committing.
- `tests/test_secrets.py`: 4 tests (76 total).

## 0.5.0 — 4 Dec 2026 (Phase 5: AI modules and CDPS model v1.0)
- **Model v1.0.0 frozen** (`config/weights.yaml`): weights EQ 20 / CF 20 / LS 30 / FR 20 / MK 10 (expert baseline kept for audit), solvency floor (LS pillar ≥ 65 → CDPS ≥ 56), anchors LS5 0.20/0.60 and FR4 on Benford MAD excess. `docs/model_card.md` v1.0.
- A1 `pipeline/ai_extract.py`: page reader (pdfplumber or pypdf), prompt P13 v1.2, deterministic normalisation (units, related-party sums, EoM vs Other Matter, credit-asset KAM rule), period guard, 30-field evaluation (`a1_accuracy.csv`, `a1_summary.csv`); stored runs in `data/raw/ai/a1_runs.jsonl`.
- A2 `pipeline/ai_textflags.py`: nine-category taxonomy, prompt P12, lexicon baseline and cross-check queue, 70-statement corpus with analyst labels (`data/raw/ai/a2_*`), evaluation and per-company signals.
- A3 `pipeline/anomaly.py`: risk-oriented Isolation Forest plus robust z-scores on the quarterly panel (FR8) and an expanding-window annual version for the back-test.
- A4 `pipeline/indicators.py` (28-indicator snapshot: TTM for Q indicators, MK1–MK5 from prices or the dated market register, rating and event rubrics) and `pipeline/score_stage.py` (knock-outs incl. analyst decisions in `data/raw/ko_decisions.csv`, contributions, top drivers, covenants, trajectory, annual history `cdps_annual.csv`).
- 5.5 `pipeline/calibration.py`, 5.6 `pipeline/backtest.py`: entropy and candidate weights, floor grid, leave-one-event-out, ±5 pp sensitivity; back-test hit rate 5/6, median lead 419 days, false alarms 2/36, AUC 0.87.
- A5 `pipeline/ai_memo.py` (facts JSON, prompt P16 v1.0, template fallback) and A6 `pipeline/guard.py` + `pipeline/reliability.py` (numeric, direction, library, dual-run checks; `ai_reliability_log.csv`). Guard fix: a plain number no longer matches 100 × a fact.
- `pipeline/run_pipeline.py`: new stages (indicators, backtest, calibration, reliability); refresh log rewritten with a fixed column set (ragged rows from earlier runs broke the Methodology page).
- Dashboard: cockpit shows verified AI insights and top drivers; Decision Desk shows the stance and memo download; Methodology shows back-test, reliability log and model card.
- `tests/test_phase5.py` adds 22 tests (72 total). Workbook v2: 212 Phase 5 cells Python = Excel.

## 0.4.0 — 3 Dec 2026 (Phase 4: analysis and forensic models)
- `pipeline/ratios.py` (steps 4.1–4.4): common-size statements, YoY and 3/5-year CAGR, QoQ/YoY quarterly growth, credit ratio suite (liquidity, solvency, coverage, efficiency, ROCE and DuPont decomposition), EBITDA→CFO bridge, FCF, CFO volatility, PBT bridge (core operating vs ordinary other income vs exceptional), 71 rule-based flags.
- `pipeline/forensic.py` (steps 4.5–4.7): Beneish M (8 variables), Altman Z'', Ohlson O (India-adapted SIZE), Piotroski F, Dechow F (Model 1), Montier C, Benford first-digit test with size-adjusted MAD and simulated p-value; detail (S&P) and summary (Screener) bases; summary-basis models for the 8 back-test firms (`models_validation.csv`).
- `pipeline/disclosure.py` (step 4.8): FY26 disclosure register (77 fields: opinion, EoM, KAMs, CARO 2020, related-party loans and guarantees, contingent liabilities) → FR5, FR6, FR7; `indicators_phase4.csv` snapshot of 22 indicators with absolute anchor scores. New `disclosure` stage in the results workflow.
- New raw data: S&P income statements FY22–FY26 (`data/raw/detail/sa_income_statement.csv`), GDP deflator (`data/raw/macro_deflator.csv`), `data/raw/disclosure_register_fy26.csv`; 21 source-log entries (167 total).
- `pipeline/clean.py`: rule A2r — exceptional items FY22–FY25 from the vendor's "other unusual items" where it equals the filed FY26 line (DBL, PNC, Ashoka, KEC; KPIL keeps the proxy); check family C12 (vendor income statement ties, 55 checks).
- `config/anchors.yaml`: names containing commas quoted (CF5, LS2 were truncated by the YAML parser).
- Dashboard pages 1–4 show interim Phase 4 views (models, cash flow, solvency, indicator snapshot).
- `tests/test_analysis.py` adds 13 tests (50 total). Workbook v1: 3,279 cells Python = Excel.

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
