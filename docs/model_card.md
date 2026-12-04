# Model card · Credit Deterioration Probability Score (CDPS)

**Version:** 1.0.0 · frozen 3 December 2026 at Tracker step 5.9 · **Owner:** Aryashree (M59B-25), IIM Ranchi
**Configuration:** `config/weights.yaml` (model_version 1.0.0), `config/anchors.yaml`, `config/covenants.yaml`
**Prompts (frozen):** P12 v1.0 text classifier · P13 v1.2 extractor · P16 v1.0 credit memo · P17 v1.0 verification checklist

## Intended use
Early-warning and decision support for a bank credit analyst reviewing exposure to listed Indian EPC contractors at
renewal, quarterly review or after material events. Output: a 0–100 score, band, trajectory, pillar scores and
contributions, top three drivers, active knock-outs and floors, and a recommended action with limit stance,
illustrative pricing, covenants and monitoring intensity.

## Not intended for
Automated credit decisions without analyst review; pricing without the lender's own policy; conclusions about fraud or
intent; financial-sector borrowers (banks, NBFCs, insurers).

## Inputs
Public consolidated statements (annual; quarterly P&L; half-yearly balance sheet and cash flow), auditor's reports and
CARO annexures, rating rationales, exchange announcements, shareholding and pledge data, daily prices.

## Method (v1.0)
* 28 indicators in five pillars. Each indicator is scored 0–100 between anchors and, where configured, blended
  70/30 with the peer percentile among the other four companies.
* Pillar = mean of scored indicators; pillars with < 60% coverage are flagged low-confidence; missing pillars are
  re-weighted pro rata.
* **Weights (calibrated, decision C2):** Earnings Quality 20%, Cash-Flow Fragility 20%, Leverage & Solvency 30%,
  Forensic Red Flags 20%, Market & Peer 10% (expert baseline 25/25/20/20/10 kept in config for audit).
* Convergence add-on: +5 when 3–4 pillars score ≥ 55, +10 when all five do.
* Floors: knock-outs KO1–KO3 → 76; KO4–KO6 → 56; **solvency floor (C3)** → 56 when the LS pillar is ≥ 65.
* Bands: Low ≤ 30, Moderate ≤ 55, Elevated ≤ 75, High > 75. Trajectory: change against the snapshot about two
  quarters earlier (≥ +5 deteriorating, ≤ −5 improving); a deteriorating trajectory moves the action one band stricter.
* Anchor changes at calibration: LS5 Ohlson probability 0.20 → 0.60 (was 0.10 → 0.50; C4); FR4 Benford scored on the
  excess of MAD over its expected value at sample size n, 0.000 → 0.009 (C1).

## Validation (step 5.6; summary basis, no look-ahead)
Six documented EPC stress events (Gayatri, Simplex, Sadbhav, HCC, Jaiprakash Associates; DBL FY22 episode) and three
controls (KNR, H.G. Infra, NCC; 36 firm-years). FY results count as public 60 days after year end; the anomaly model
is fitted on an expanding window. Only 13 of 28 indicators can be computed from summary statements for 2014–2022.

| Model | Hits (≥ 56) | Median lead | False alarms | AUC |
|---|---|---|---|---|
| Expert baseline 25/25/20/20/10 | 0 / 6 | – | 3 / 36 | 0.71 |
| Leverage tilt, no floor | 1 / 6 | 419 days | 2 / 36 | 0.81 |
| **CDPS v1.0 (tilt + solvency floor 65)** | **5 / 6** | **419 days** | **2 / 36** | **0.87** |
| Ohlson O probability alone (≥ 0.50) | 5 / 6 | 1,264 days | 2 / 33 | 0.93 |
| Altman Z'' alone (distress zone) | 1 / 6 | 302 days | 0 / 36 | 0.91 |
| Beneish M alone (≥ −1.78) | 1 / 6 | 471 days | 6 / 32 | 0.27 |

Leave-one-event-out choice of the floor threshold picks 65 every time and still hits 5 of 6 held-out events.
Missed: Gayatri Projects — flagged in FY15–FY17 but back in the Moderate band in FY18–FY19 (45, 35) before its
November 2019 default, a warning that faded. The two false alarms are the KNR control in FY25–FY26 (66, 59), raised by
the earnings-quality and cash-flow pillars (operating cash flow below zero, working-capital days 255 → 523) while KNR
carries almost no debt and is rated AA. Ohlson alone ranks the sample better: the CDPS is not claimed to beat a single distress model on
default prediction; its added value is breadth (earnings quality, disclosure, market and text signals that the
back-test cannot observe) and explanation. Six events is a very small sample; treat these figures as illustrative.

## AI components and measured reliability (steps 5.1–5.3, 5.7–5.8)
| Module | Test | Result |
|---|---|---|
| A1 extraction (P13) | 30-field sample, 5 auditor's reports | 24 fields accepted; 100% correct with v1.2 (v1.1: 95.8%); 6 DBL fields rejected by the period guard (source served the FY25 report) |
| A2 text classifier (P12) | 70 statements, 10 rating documents | category accuracy 95.7% / 98.6% (runs A/B); red-flag precision 100%, recall 88–93%; dual-run agreement 94.3%; lexicon baseline 90.0% |
| A3 anomaly | seed stability | Spearman 0.995 between seeds 42 and 7 |
| A5 memo (P16) | DBL sample, two runs | run A passes numeric (26/26), direction and covenant checks; run B blocked by the numeric check (a −20.6% change written as +0.206); structured agreement 0.93 |

Reference labels and register values were prepared by the AI-assisted analyst and await human verification
(`human_verified = pending`); accuracy figures should be read as agreement with that reference until signed off.

## Known limitations
Small universe and event sample; quarterly balance sheets unavailable (half-yearly carried forward); summary-basis
proxies in the back-test (rules BT1–BT4); Benford tests have low power on statement line items; market indicators use a
dated register until the daily price job has a year of history (from December 2026 they use `prices.csv`); the
trajectory compares today's score with the FY25 annual score until a snapshot at least 182 days old exists (June
2027), so "Deteriorating"/"Improving" is provisional and the dashboard says so; public data cannot see account conduct (SMA status,
stock statements); the H1 FY27 filings are shown in the memo as post-period facts but are not yet in the score.

## Use in the dashboard and human oversight (Phases 6-7)
The score, band and action are shown with their drivers, the verified narrative and the covenant tests. The analyst
decides: knock-out reviews are recorded in `data/raw/ko_decisions.csv`, AI outputs need sign-off in
`data/raw/ai/signoff.csv`, and any override of the model's action (at most one band, with the evidence) is written
in the credit memo. The red-team review (P22) changed the DBL stance from the model's "renew; enhance only with
conditions" to an analyst override of "renew at existing limits, no enhancement" pending the H1 FY27 cash-flow
explanation.

## Change control
Any change to weights, anchors, floors or prompt wording bumps the version (1.0.x for wording, 1.x for scoring), is
logged in CHANGELOG.md and the Prompt Logbook, and is re-run through the back-test and the Checks sheet of the workbook.
