# Model card · Credit Deterioration Probability Score (CDPS)

**Version:** 0.1.0-design (frozen as 1.0 at Tracker step 5.9) · **Owner:** Aryashree (M59B-25), IIM Ranchi

## Intended use
Early-warning and decision support for a bank credit analyst reviewing exposure to listed Indian EPC contractors at renewal, quarterly review or after material events. Output: a 0–100 score, band, trajectory, pillar contributions, active knock-outs, and a recommended action with covenants and monitoring intensity.

## Not intended for
Automated credit decisions without analyst review; pricing without the lender's own policy; conclusions about fraud or intent; financial-sector borrowers (banks, NBFCs, insurers).

## Inputs
Public consolidated financial statements (annual, quarterly P&L, half-yearly balance sheet and cash flow), notes to accounts, auditor's reports, rating rationales, exchange announcements, shareholding and daily market prices.

## Method
28 indicators in five pillars (Earnings Quality 25%, Cash-Flow Fragility 25%, Leverage & Solvency 20%, Forensic Red Flags 20%, Market & Peer 10%). Each indicator scored 0–100 between literature or policy anchors, blended 70/30 with peer percentile where configured. Pillars averaged with pro-rata re-weighting for gaps; a convergence add-on (+5 for 3–4 pillars ≥ 55, +10 for all five) and knock-out floors (56 or 76) applied. See `config/`.

## Validation plan (Phase 5)
Back-test on documented EPC stress events (sub-investment-grade downgrade, default, insolvency) and controls, using only data filed before each event: hit rate, false-alarm rate, AUC, median lead time. Sensitivity of ±5 pp on pillar weights; entropy-weight comparison.

## Known limitations
Small universe; quarterly balance sheets unavailable (half-yearly carried forward); Benford tests have low power on small samples; Ohlson size term needs an Indian price-level adjustment; anchors are judgement-based until calibrated; public data cannot see account conduct (SMA status, stock statements).

## AI components and safeguards
A1 extraction, A2 text classification and A5 narrative use an LLM. All AI text is grounded on computed facts and passes the reliability guard (number match within ±0.5%, direction check, dual-run agreement) before display; analyst sign-off is logged.
