# Changelog

## 0.1.0 — 3 Dec 2026 (Phase 0)
- Repository scaffold: pipeline package, Streamlit app shell, configuration, tests, workflows.
- CDPS design encoded in `config/` (28 indicators, weights, convergence, knock-outs, bands, decision matrix, covenants).
- Implemented: scoring engine, reliability guard core, market ingestion with retries, refresh orchestrator, alerts stage.
- `data/events.csv` seeded with events verified in Phase 1 research.
- Workflows: daily, weekly and results refresh; CI with lint, tests and an offline smoke run.
