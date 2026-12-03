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
| Earnings Quality | 25% | CFO/PAT · Sloan accruals · Beneish M · non-operating share of PBT |
| Cash-Flow Fragility | 25% | CFO/EBITDA · FCF margin · CCC (incl. contract assets) · ΔNWC days · CFO volatility |
| Leverage & Solvency | 20% | ND/EBITDA · ICR · cash DSCR · Altman Z'' · Ohlson O · Piotroski F |
| Forensic Red Flags | 20% | receivable stretch · Montier C · Dechow F · Benford MAD · RPT · contingent liabilities · audit signal · AI anomaly |
| Market & Peer | 10% | excess return · drawdown · promoter pledge · rating action · governance events |

Bands: **0–30 Low · 31–55 Moderate · 56–75 Elevated · 76–100 High.** Full specification: `config/anchors.yaml`, `config/weights.yaml`.

## Repository map

| Path | What it holds |
|---|---|
| `app/` | Streamlit dashboard: `Home.py` (Credit Cockpit) + 6 pages |
| `pipeline/` | Refresh pipeline; `run_pipeline.py` is the entry point |
| `config/` | Universe, indicator anchors, weights and decision matrix, covenants, refresh schedule |
| `prompts/` | Versioned production prompts used by the AI modules |
| `data/` | `raw/`, `processed/`, `history/`, `events.csv` (see `data/README.md`) |
| `tests/` | Unit tests for scoring, guard and configuration |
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

## Build status by tracker step

| Component | Status |
|---|---|
| Configuration (universe, 28 indicators, weights, covenants, schedules) | ✅ v0.1 design |
| CDPS scoring engine (anchors, peer blend, pillars, convergence, knock-outs, trajectory, decision) | ✅ core + tests |
| Reliability guard (numeric fact-check, direction check) | ✅ core + tests |
| Market data ingestion with retries and stale fallback | ✅ |
| Scheduled workflows and CI | ✅ |
| Dashboard shell (cockpit, decision matrix, methodology, events register) | ✅ shell |
| Fundamentals ingestion, cleaning, ratios, forensic models | ⏳ Phases 2–4 |
| AI extraction, text NLP, anomaly detection, memo agent | ⏳ Phase 5 |
| Full dashboard pages, alerts, what-if | ⏳ Phase 6 |

Pending stages report `pending` in `data/processed/refresh_log.csv` instead of failing, so scheduled runs stay green while the project is built.

## Sources and methods

Beneish (1999); Altman (1968, 2005); Ohlson (1980); Piotroski (2000); Sloan (1996); Dechow, Ge, Larson & Sloan (2011); Montier (2008); Nigrini (2012); Liu, Ting & Zhou (2008); RBI Master Directions on Fraud Risk Management (2024). Full verified reference list in the project report.

Code: MIT licence (see `LICENSE`). Data: public sources used for academic analysis (see `data/README.md`).
