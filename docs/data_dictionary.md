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
| Screener folds exceptional items into Other Income | EQ4 would mix recurring and one-off income | Exceptional amounts for DBL and ASHOKA taken from results notes (events and half-year files); Phase 3 workbook splits them |
| Half-year CFO for peers not yet extracted | CF indicators use annual CFO for peers | Results workflow (Phase 5) extracts H1 CFO from NSE/BSE PDFs; DBL H1 FY27 standalone CFO recorded (partial) |
| KEC promoter pledge not found | MK3 missing for KEC | Left blank; pillar-coverage rule (60%) keeps the MK pillar scorable |
| KPIL pledge history before Sep-2025 from one aggregator | Trend may be mis-dated by a quarter | Flagged `partial`; latest three quarters verified on two sources |
| Contingent liabilities, RPT exposure and contract assets need annual-report notes | FR5 and FR6 not yet populated | DBL FY26 annual report fetch failed (BSE PDF blocked); collected in Phase 3 from the company website copy |
| Validation firms on standalone basis | Not directly comparable with consolidated universe | Back-test compares each firm with its own history and the standalone peer group only |
| Price history | MK1 and MK2 need 12 months of daily prices | Daily job populates `prices.csv`; snapshot drawdowns used as a seed |
