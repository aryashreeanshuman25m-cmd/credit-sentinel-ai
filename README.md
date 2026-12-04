# 🛡️ Credit Sentinel AI

**An AI-powered early-warning and decision-support system for bank credit exposure to Indian EPC contractors.**

Working with AI (WAI) project · Financial Statement Analysis and Forensic Auditing (FSAFA) · Term V · IIM Ranchi

| | |
|---|---|
| **User** | Credit analyst / relationship manager on a bank's mid- and large-corporate infrastructure & EPC desk |
| **Problem** | Lagging single-ratio indicators stay benign while receivables stretch, cash conversion weakens and one-off gains lift profit |
| **Decision** | Sanction / renew / enhance / reduce / exit; fund-based and BG/LC limit stance; pricing; covenants; monitoring; EWS escalation |
| **New metric** | Credit Deterioration Probability Score (CDPS, 0–100): 5 pillars, 28 indicators, convergence add-on, knock-out floors, trajectory |
| **Companies** | Dilip Buildcon (primary) · PNC Infratech · Ashoka Buildcon · KEC International · Kalpataru Projects International |
| **Refresh** | Daily (market, 16:30 IST) · weekly (events, ratings, pledge) · on results (fundamentals) via GitHub Actions |

> **Disclaimer.** Academic prototype on public data. Forensic indicators are signals that warrant investigation, not findings of wrongdoing. Pricing and covenant outputs are illustrative.

## How it works

```
public data ──► ingest ──► clean & verify ──► ratios + forensic models ──► AI layer ──► CDPS ──► decision
(Screener, NSE/BSE,            (integrity            (M, Z'', O, Piotroski F,     A1 extraction        5 pillars   action, limit,
 Yahoo, annual reports,         checks)               Dechow F, C, Benford)        A2 text red flags    + add-on    pricing, covenants,
 rating rationales)                                                                A3 anomalies         + floors    monitoring
                                                                                   A5 memo ─► A6 guard
```

| Pillar | Weight | Indicators |
|---|---|---|
| Earnings Quality | 20% | CFO/PAT · Sloan accruals · Beneish M · non-operating share of PBT |
| Cash-Flow Fragility | 20% | CFO/EBITDA · FCF margin · CCC (incl. contract assets) · ΔNWC days · CFO volatility |
| Leverage & Solvency | 30% | ND/EBITDA · ICR · cash DSCR · Altman Z'' · Ohlson O · Piotroski F |
| Forensic Red Flags | 20% | receivable stretch · Montier C · Dechow F · Benford MAD · RPT · contingent liabilities · audit signal · AI anomaly |
| Market & Peer | 10% | excess return · drawdown · promoter pledge · rating action · governance events |

Bands: **0–30 Low · 31–55 Moderate · 56–75 Elevated · 76–100 High.** Model v1.0 (frozen 3-Dec-2026, weights after calibration). Full specification: `config/anchors.yaml`, `config/weights.yaml`, `docs/model_card.md`.

## Repository map

| Path | What it holds |
|---|---|
| `app/` | Streamlit dashboard: `Home.py` (Credit Cockpit) + 6 pages |
| `pipeline/` | Refresh pipeline; `run_pipeline.py` is the entry point |
| `config/` | Universe, indicator anchors, weights and decision matrix, covenants, refresh schedule |
| `prompts/` | Versioned production prompts used by the AI modules |
| `data/` | `raw/`, `processed/`, `history/`, `events.csv` (see `data/README.md`) |
| `tests/` | Unit, pipeline and dashboard tests (every page for every borrower; Streamlit AppTest in CI) |
| `docs/` | Model card, data dictionary, deliverables index |
| `.github/workflows/` | `refresh_daily`, `refresh_weekly`, `refresh_results`, `ci` |

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-dev.txt
pytest -q                                              # unit tests
python -m pipeline.run_pipeline --mode daily           # refresh (needs internet for prices)
streamlit run app/Home.py                              # dashboard at http://localhost:8501
```

First-time GitHub, Actions and Streamlit Cloud set-up: see **[SETUP.md](SETUP.md)**.

## Dashboard

Live: **https://credit-sentinel-ai-aryashree.streamlit.app** · static fallback: `docs/snapshot/index.html` (rebuilt by the weekly and results refreshes; can be served with GitHub Pages from `/docs`).

| Page | Question it answers |
|---|---|
| Credit Cockpit (`Home.py`) | How is the borrower doing, why, and what to do: verdict line, CDPS gauge, trajectory, action, pillars, verified AI insights, trend with events, top red flags, investigate next, alerts |
| Earnings Quality & Forensics | Is profit real? PBT bridge, Beneish M, Dechow F, Montier C, Benford, AI anomaly, audit and disclosure, text red flags |
| Cash Flow & Working Capital | Is profit turning into cash? CFO vs EBITDA and PAT, working-capital days, half-year cash flow |
| Leverage & Solvency | Can it service debt? ND/EBITDA and ICR (TTM) against covenant lines, Altman Z'' and Ohlson, ratings, pledge |
| Peer Benchmarking | Company-specific or sector-wide? Ranking, CF vs LS scatter, archetypes and portfolio stance, 5 x 28 heatmap |
| Decision Desk | What should I do? Action, covenant tests vs current values, monitoring triggers, what-if simulator, credit memo (Word, JSON) |
| Methodology & Audit Trail | Can I trust it? Score method, sources, back-test, calibration, AI reliability log, checks, refresh log, model card |

**Alerts.** Every refresh rebuilds `data/processed/alerts.csv` from the dated snapshots in `data/history` (band change, CDPS move of 5+ points, new knock-out, +5 points in a quarter). New alerts open a GitHub issue, so GitHub e-mails the repository owner; a failed refresh opens an issue too.

## Build status

| Phase | Status |
|---|---|
| 0-1 Set-up, problem, literature | ✅ |
| 2-3 Data collection and preparation (panels, integrity checks) | ✅ |
| 4 Ratios, cash flow, earnings quality, distress and forensic models | ✅ |
| 5 AI modules A1-A6, CDPS engine, calibration, back-test, model v1.0 freeze | ✅ |
| 6 Dashboard (7 pages), scheduled refresh, alerts, snapshot, tests | ✅ |
| 7 Credit view, peer insights, recommendations, roadmap, ethics, red team | ✅ (see docs/) |
| 8-10 Report, deck and video, QA and submission | ⏳ |

## Sources and methods

Beneish (1999); Altman (1968, 2005); Ohlson (1980); Piotroski (2000); Sloan (1996); Dechow, Ge, Larson & Sloan (2011); Montier (2008); Nigrini (2012); Liu, Ting & Zhou (2008); RBI Master Directions on Fraud Risk Management (2024) and RBI (Commercial Banks – Fraud Risk Management) Directions, 2026. Full verified reference list in the project report.

Code: MIT licence (see `LICENSE`). Data: public sources used for academic analysis (see `data/README.md`).
