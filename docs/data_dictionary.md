# Data dictionary (Tracker step 2.10, completed 3 Dec 2026)

All amounts are in Rs crore unless stated. The fiscal year ends in March (FY26 = Apr-2025 to Mar-2026).
Universe companies use **consolidated** statements; validation-set firms use **standalone** statements
(the Screener default view) so the back-test peer group is internally consistent.
Every file carries a `source` and, where facts were curated by hand, a `verified` flag
(`yes` = checked against a primary or two independent secondary sources; `partial` = one secondary
source or an approximate date; `no` = not found, value left blank). The full list is in `data/source_log.csv` (125 entries).

## 1. Files

| File | Grain | Rows (3-Dec-2026) | Built by | Refresh |
|---|---|---|---|---|
| `data/raw/screener/<ID>_screener_<YYYYMMDD>.txt` | company × section × metric × period | 5 files | Analyst transcription of Screener page | After each results season |
| `data/processed/fundamentals_long.csv` | id, statement, metric, period | 3,045 | `pipeline/ingest_screener.py` | Every pipeline run |
| `data/processed/annual_<ID>.csv`, `quarterly_<ID>.csv` | wide views | 10 | `ingest_screener.py` | Every run |
| `data/processed/bs_check.csv` | id × balance-sheet date | 65 | `ingest_screener.py` | Every run |
| `data/raw/validation/<ID>_standalone_<YYYYMMDD>.csv` | metric × year | 8 files | Analyst transcription | Static (back-test) |
| `data/raw/validation_events.csv` | firm | 10 | Analyst | Static |
| `data/raw/ratings_history.csv` | rating action | 31 | Analyst; weekly job re-reads | Weekly |
| `data/raw/pledge.csv` | company × quarter | 33 | Analyst | Quarterly |
| `data/raw/audit_disclosures.csv` | company × FY | 7 | Analyst | Annual (May–Jul) |
| `data/raw/halfyear_DBL.csv` | metric × period | 19 | Analyst | Half-yearly |
| `data/raw/market_snapshot.csv` | company | 5 | Analyst seed | Replaced by `prices.csv` |
| `data/raw/prices.csv` | ticker × trading day | built by job | `pipeline/ingest_market.py` (yfinance) | Daily 16:30 IST |
| `data/events.csv` | dated event | 34 | Analyst; weekly job | Weekly |
| `data/source_log.csv` | source | 125 | Generated from the files above | With each data change |

## 2. Fundamentals: Screener metric to model variable

| Model variable | Screener metric (statement) | Definition / treatment | Freq | Used in |
|---|---|---|---|---|
| revenue | Sales (pl) | Revenue from operations | A, Q, TTM | Growth, DSO, FR1, FR2 |
| opex | Expenses (pl) | Operating expenses before D&A | A, Q | Margin |
| ebitda | Operating Profit (pl) | Sales − Expenses; **excludes other income** | A, Q | CF1, LS1, LS2 |
| other_income | Other Income (pl) | Includes exceptional gains on Screener; split using results notes (see §4) | A, Q | EQ4 |
| finance_cost | Interest (pl) | Finance costs | A, Q | LS2 |
| dep | Depreciation (pl) | D&A | A, Q | EBIT |
| pbt | Profit before tax (pl) | After other income and exceptionals | A, Q | EQ4 denominator |
| tax_rate | Tax % (pl) | Effective tax rate, % | A, Q | EQ5 |
| pat | Net Profit (pl) | Consolidated PAT incl. minority share | A, Q | EQ1, EQ2 |
| equity | Equity Capital + Reserves (bs) | Net worth (owners + minority as reported by Screener) | A, H | LS3, FR5, FR6 |
| total_debt | Borrowings (bs) | Long + short-term borrowings incl. lease liabilities | A, H | LS1, LS3 |
| other_liabilities | Other Liabilities (bs) | Payables, advances, provisions | A, H | Balance check |
| fixed_assets, cwip, investments | (bs) | As reported | A, H | Capex intensity |
| other_assets | Other Assets (bs) | Receivables, contract assets, inventory, cash, loans | A, H | Working capital |
| cfo, cfi, cff | Cash from Operating / Investing / Financing Activity (cf) | Annual only on Screener; H1 from results (§4) | A | EQ1, CF1, CF2, CF5 |
| debtor_days, inventory_days, payable_days, ccc, wc_days | Ratios | Screener definitions (year-end balances ÷ sales × 365) | A | CF3, CF4, FR1 |
| roce | ROCE % (ratios) | EBIT ÷ capital employed | A | Context |
| promoter_pct, fii_pct, dii_pct, public_pct, shareholders | Shareholding | % of equity at quarter end; number of holders | Q | MK3 context, MK5 |

**Period coding.** `period` is the last day of the period (2026-03-31 for FY26; 2026-09-30 for the
Sep-2026 quarter or half-year balance sheet). `period_type` is `annual`, `quarterly`, `half_year`
(Sep balance sheet) or `ttm`.

**Balance-sheet identity.** Equity + Reserves + Borrowings + Other Liabilities = Total = Fixed Assets
+ CWIP + Investments + Other Assets. Tolerance is Rs 4 crore for rounding. Result on 3-Dec-2026:
**65 of 65 periods pass** for the universe, and all 8 validation files pass (maximum gap Rs 2 crore).

## 3. Curated registers

| File | Field | Definition | Allowed values |
|---|---|---|---|
| ratings_history | rating, outlook_watch | Long-term scale symbol and outlook or watch | AAA…D; Stable / Positive / Negative / Rating Watch … |
| ratings_history | action | Agency action | assigned, reaffirmed, upgraded, downgraded, outlook revised, placed on watch, withdrawn |
| pledge | pledged_pct_of_promoter | Pledged and encumbered promoter shares ÷ promoter shares × 100 | 0–100; blank if not found |
| audit_disclosures | opinion | Audit opinion type | unmodified / qualified / adverse / disclaimer |
| audit_disclosures | emphasis_of_matter | Subject of any EoM paragraph | free text or `none` |
| audit_disclosures | key_audit_matters | KAM titles, pipe-separated | free text |
| audit_disclosures | fr7_rubric_hint | Analyst pre-score for FR7 (0/25/50/75/100) | Confirmed in Phase 3 |
| events | type | rating, regulatory, audit, results, pledge, shareholding, monetisation, subsidiary, market | — |
| events | ko_candidate | Knock-out trigger the event may activate | KO1–KO6, `KO4-review`, `no` |

## 4. Known gaps and how they are handled

| Gap | Effect | Handling |
|---|---|---|
| Screener folds exceptional items into Other Income | EQ4 would mix recurring and one-off income | **Resolved in Phase 3 (rule A2):** FY26 split from NSE filings for all five; FY22–FY25 use disposal gains from the cash-flow reconciliation as a flagged proxy; refined from annual reports in step 4.8 |
| Half-year CFO for peers not yet extracted | CF indicators use annual CFO for peers | Results workflow (Phase 5) extracts H1 CFO from NSE/BSE PDFs; DBL H1 FY27 standalone CFO recorded (partial) |
| KEC promoter pledge not found | MK3 missing for KEC | **Closed in Phase 3:** 0% pledged Mar-24 to Sep-26 (Equitymaster quarterly series; MarketsMojo and PL Capital for Sep-26) |
| KPIL pledge history before Sep-2025 from one aggregator | Trend may be mis-dated by a quarter | Flagged `partial`; latest three quarters verified on two sources |
| Contingent liabilities and RPT exposure need annual-report notes | FR5 and FR6 not yet populated | Moved to step 4.8. Contract assets are now covered through standardised receivables (rule A1) |
| Validation firms on standalone basis | Not directly comparable with consolidated universe | Back-test compares each firm with its own history and the standalone peer group only |
| Price history | MK1 and MK2 need 12 months of daily prices | Daily job populates `prices.csv`; snapshot drawdowns used as a seed |

## 5. Phase 3 panels (data/processed)

All values Rs crore; FYxx = year ending 31 March 20xx; consolidated for the universe, standalone for the validation set. Built by `pipeline/clean.py` (results workflow), offline from local files.

| File | Grain | Content |
|---|---|---|
| panel_annual.csv | company × fiscal year (FY15–FY26) | Screener statements, S&P detail (FY22–FY26), filed exceptional items, derived ratios, winsorised copies (`*_w`) |
| panel_halfyear.csv | company × Mar-26 / Sep-26 | NSE filing balance sheet, H1 flows, filed net debt; PNC Sep-26 Screener summary only |
| panel_quarterly.csv | company × quarter (Sep-23 to Sep-26) | Quarterly P&L, rolling TTM, latest balance sheet on or before the quarter end (`bs_date`, `bs_age_months`) |
| panel_validation.csv | firm × fiscal year | Back-test firms on the same variable names (summary level) |
| checks_log.csv | one row per check | check, id, period, metric, expected, actual, diff, tolerance, status (pass / explained / info / fail), note |
| cleaning_log.csv | one row per adjustment | rule, id, period, variable, action, before, after, reason |

### Key derived variables

| Variable | Definition | Used by |
|---|---|---|
| rec_incl_ca | Current trade receivables + current contract assets (S&P standardised) | CF3, FR1 |
| rec_noncurrent | Non-current receivables (retention, HAM annuity under the financial-asset model) | Forensic monitoring |
| dso_incl_ca, dio, dpo | Balance ÷ revenue × 365 (revenue basis for all three, so EPC firms compare like for like) | CF3 |
| ccc_incl_ca | dso_incl_ca + dio − dpo | CF3 |
| nwc_days | (rec_incl_ca + inventory − trade payables − contract liabilities) ÷ revenue × 365 | CF4 (Δ) |
| rec_stretch_pp | Receivable growth − revenue growth, percentage points | FR1 |
| exceptional_items | Filed (FY26) or disposal-gain proxy (FY22–FY25); `exceptional_source` says which | EQ4 |
| other_income_ordinary | other_income_reported − exceptional_items | EQ4 |
| non_op_share_pbt | other_income_reported ÷ PBT (missing when PBT ≤ 0) | EQ4 |
| interest, ebitda | Filed-results basis (`interest_basis`); vendor values kept as `interest_vendor`, `ebitda_vendor` | LS1, CF1 |
| icr_ebit | (EBITDA − depreciation) ÷ finance cost | LS2 |
| net_debt | Borrowings + lease liabilities − cash − short-term investments | LS1 |
| capex_net, fcf, fcf_margin | Gross capex − disposals; CFO − capex_net; fcf ÷ revenue | CF2 |
| sloan_accruals | (PAT − CFO) ÷ average total assets (`sloan_accruals_total` also deducts CFI) | EQ2 |
| cash_dscr | (CFO + interest paid) ÷ (interest paid + prior-year current maturities of long-term debt) | LS3 |
| cfo_ebitda_3y, cfo_pat_3y | Three-year sums | CF1, EQ1 |

### Cleaning rules (cleaning_log.csv)

A1 receivables include contract assets · A1b non-current receivables separated · A2 exceptional-item proxy before FY26 · A3 net-debt definition · A4 EQ4 missing when PBT ≤ 0 · A5 FCF on net capex where disposals exceed half of capex · A6 winsorisation of peer-percentile copies at pooled p5–p95 (raw kept) · A7 finance cost and EBITDA on the filed-results basis · A7b FY22–FY24 estimate for the same reclassification · M1 half-yearly balance sheet carried forward · M2 detail coverage FY22–FY26 · M3 PNC Sep-26 summary only · M4 validation set summary only.


## 6. Phase 4 outputs (data/processed)

| File | Grain | Content | Step |
|---|---|---|---|
| analysis_annual.csv | company × FY (60 rows) | common-size (cs_*_pct_rev / _pct_ta), growth (yoy_*, cagr3_*, cagr5_*), ratio suite, cash-flow and earnings-quality measures | 4.1–4.4 |
| analysis_quarterly.csv | company × quarter | QoQ / YoY growth, TTM margins, TTM EBIT cover, TTM other-income share | 4.1 |
| analysis_flags.csv | flag rows | discontinuity (\|YoY\| ≥ 50%, common-size shift ≥ 10 pp), sign change, cash-profit divergence, one-off dependence; threshold on every row | 4.1, 4.3, 4.4 |
| profit_bridge.csv | company × FY22–FY26 | PBT = core operating PBT (EBITDA − D&A − finance cost) + ordinary other income + exceptional items | 4.4 |
| models_annual.csv | company × FY | benD_* / benS_* (Beneish), altD_* / altS_* (Altman Z''), ohlD_* / ohlS_* (Ohlson), pioD_* / pioS_* (Piotroski), dec_* (Dechow), mon_* (Montier); D = detail basis, S = summary basis | 4.5–4.7 |
| models_validation.csv | back-test firm × FY | summary-basis Beneish, Altman, Ohlson, Piotroski (input to step 5.6) | 4.6 |
| benford_summary.csv | company × scope | n, digit shares, MAD, chi-square, Nigrini band, expected MAD for n, excess MAD, simulated p-value | 4.7 |
| disclosure_flags.csv | company (FY26) | opinion, EoM, KAMs, FR5 related-party intensity, FR6 contingent liabilities ÷ NW, FR7 audit signal, KO flags | 4.8 |
| indicators_phase4.csv | company × indicator | FY26 value and absolute anchor score for EQ1–FR7 (FR8 and MK in Phase 5) | 4.8 |
| reconciliation_log.csv | metric | cells compared, numeric/blank agreement, max difference (Python vs Excel) | 4.9 |

### Adaptation rules (Phase 4)

| Rule | Variable | Rule |
|---|---|---|
| A2r | exceptional_items FY22–FY25 | Vendor "other unusual items" when it equals the filed FY26 exceptional line within Rs 4 Cr; else disposal-gain proxy (KPIL) |
| A8 | gross margin (Beneish GMI, Piotroski F8) | (revenue − cost of revenue − other operating expenses) ÷ revenue; the vendor moves sub-contracting between the two cost lines |
| A9 | retained earnings (Altman X2) | other equity − securities premium; the vendor's retained-earnings line is frozen for Ashoka FY24–FY26 |
| A10 | Ohlson SIZE | ln(total assets in USD million at 1968-69 prices) = ln(TA Rs crore × 10 ÷ (deflator_t ÷ 4.10) ÷ 7.50) |
| A11 | summary basis | receivables via debtor days; gross margin via EBITDA margin; AQI = SGAI = 1; working capital = other assets − other liabilities; Piotroski on 8 signals |
| D1 | FR7 | modified opinion 100; mid-term auditor change 75; EoM or material adverse CARO 50; KAM on credit-relevant asset quality 25; routine revenue KAM = baseline 0 |
| D2 | FR5 | (loans + guarantees to related parties, CARO iii) ÷ consolidated net worth |
| D3 | FR6 | consolidated contingent liabilities (vendor series whose net worth ties to the panel) ÷ net worth; standalone kept as sensitivity |

Benford note: with a few hundred statement lines the MAD expected under a perfect Benford distribution is about 0.012, so the fixed Nigrini bands (0.006 / 0.015) overstate nonconformity; benford_summary.csv reports the expected MAD and a simulated p-value, and step 5.5 should score FR4 on excess MAD.


## 7. Phase 5 outputs (data/processed unless stated)

| File | Grain | Content |
|---|---|---|
| `indicators_latest.csv` | company × indicator (140) | value, period, source, as_of — the CDPS input |
| `indicators_annual.csv` | company × FY × indicator | detail-basis history FY22–FY26 (no look-ahead) |
| `knockouts.csv` | active knock-out | rule, reason, source (rules or analyst decision) |
| `cdps_latest.csv` | company | CDPS, base, add-on, floor, band, previous, trajectory, decision fields, pillars, coverage, contributions, knock-outs, top drivers, covenants |
| `cdps_indicators.csv` | company × indicator | value, absolute score, peer percentile, final score, points added |
| `cdps_annual.csv` | company × FY | CDPS history FY22–FY26 |
| `anomalies.csv`, `anomaly_latest.csv` | company × quarter | Isolation Forest score and percentile (risk-oriented and two-sided), robust z by feature, top contributors; FR8 |
| `text_flags.csv`, `textflags_eval.csv`, `textflags_company.csv` | statement / system / company | A2 labels (gold, LLM runs, lexicon), metrics, red flags by category, tone |
| `extraction_results.csv`, `a1_accuracy.csv`, `a1_summary.csv` | run × company / field | A1 normalised records, field outcomes, accuracy and agreement |
| `backtest_indicators.csv`, `backtest_scores.csv`, `backtest_events.csv`, `backtest_metrics.csv` | firm-year / event | back-test inputs, CDPS, hits and lead times, model comparison |
| `calibration_*.csv` | candidate / threshold / company | entropy weights, candidates, floor grid, leave-one-event-out, sensitivity |
| `facts/<ID>.json`, `narratives.json`, `a5_guard.csv` | company | facts for the memo agent, published narrative and its status, guard results |
| `ai_reliability_log.csv` | check | every AI reliability check with analyst sign-off status |
| `data/history/cdps_<date>.csv` | company | dated CDPS snapshot (trajectory, alerts) |
| `data/raw/market_returns.csv` | company | dated 12-month return, index return and 52-week drawdown (fallback for MK1/MK2) |
| `data/raw/ko_decisions.csv` | decision | analyst knock-out decisions (KO4 PNC active; KEC not active) |
| `data/raw/ai/` | — | stored AI runs (A1 jsonl, A2 corpus and runs, A5 memo runs) and `signoff.csv` (to be filled by the analyst) |

## 8. Phase 6 outputs

| File | Grain | Contents |
|---|---|---|
| `data/processed/alerts.csv` | alert | date, id, rule (BAND, MOVE, KO, QTR), severity, CDPS and band before/after, detail, compared_with; rebuilt from `data/history` on every run |
| `.alerts_new.md` (not committed) | run | new alerts of the latest run; the workflow turns it into a GitHub issue |
| `docs/snapshot/index.html` | refresh | static, self-contained snapshot of the cockpit, decision, peers, alerts and validation (weekly and results runs) |
| `data/history/cdps_<IST date>.csv` | day | CDPS snapshot per refresh day (India date); future-dated files are removed |

Dashboard helpers: `pipeline/decision.py` (what-if, covenant tests, monitoring triggers, Word memo),
`pipeline/peers.py` (archetypes, portfolio stance, differentiators), `pipeline/exhibits.py` + `pipeline/charts.py`
(the 16 named exhibits).
