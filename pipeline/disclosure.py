"""Disclosure forensics (Tracker step 4.8): FR5 related-party intensity, FR6 contingent liabilities, FR7 audit signal.

Input  data/raw/disclosure_register_fy26.csv  one row per company x field, extracted with AI assistance from the
       standalone auditor's report (opinion, EoM, KAMs, CARO 2020) and a consolidated vendor balance sheet
       (contingent liabilities). Every row carries its source URL and a human_verified flag.
Output data/processed/disclosure_flags.csv; indicators_phase4.csv (FY26 indicator values from Phase 4,
       with the absolute anchor score - peer blend, coverage, convergence and knock-outs come in step 5.4)

Rules
  D1 FR7 rubric (config/anchors.yaml): modified opinion 100; mid-term auditor change 75; Emphasis of Matter or a
     material adverse CARO remark 50; KAM on credit-relevant asset quality (recoverability of receivables, contract
     assets, or loans/investments in group companies) 25; otherwise 0. A revenue-recognition KAM for construction
     contracts appears for every EPC company and is treated as baseline. "Material adverse CARO" = default, wilful
     defaulter, fraud, cash losses, going-concern uncertainty, short-term funds used long-term, or undisputed
     statutory dues in arrears > 6 months above Rs 1 Cr.
  D2 FR5 = (loans + guarantees outstanding to related parties, CARO clause iii, standalone) / consolidated net worth.
     The denominator is consolidated for comparability with the rest of the model; standalone net worth is lower
     for holding structures, so FR5 is a conservative (low) reading for DBL, PNC and Ashoka.
  D3 FR6 = consolidated contingent liabilities (claims not acknowledged and other contingent items, vendor series
     whose net worth ties to the panel) / consolidated net worth. Standalone figures are kept as a sensitivity.
"""
from __future__ import annotations

import pandas as pd

from . import config
from ._stage import ok

REG = config.RAW_DIR / "disclosure_register_fy26.csv"
OUT = config.PROCESSED_DIR / "disclosure_flags.csv"
CARO_MATERIAL_CR = 1.0


def load_register() -> pd.DataFrame:
    return pd.read_csv(REG)


def fr7(f: dict) -> tuple[int, str]:
    if str(f.get("opinion", "")).lower() not in ("unmodified", ""):
        return 100, "modified opinion"
    if str(f.get("auditor_change_mid_term", "no")).lower() == "yes":
        return 75, "mid-term auditor change"
    eom = str(f.get("emphasis_of_matter", "none")).lower()
    caro = str(f.get("caro_adverse_material", "no")).lower() == "yes" or \
        float(f.get("caro_vii_undisputed_overdue", 0) or 0) > CARO_MATERIAL_CR
    if not eom.startswith("none") or caro:
        return 50, "emphasis of matter" if not eom.startswith("none") else "material adverse CARO remark"
    if str(f.get("kam_credit_asset_quality", "no")).lower() == "yes":
        return 25, "KAM on credit-relevant asset quality"
    return 0, "clean (baseline revenue KAM only)"


def build(reg: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cid, g in reg.groupby("id"):
        f = dict(zip(g["field"], g["value"], strict=True))
        num = lambda k, f=f: float(f.get(k, 0) or 0)  # noqa: E731
        nw = num("net_worth_consolidated_vendor")
        rpt = num("caro_iii_guarantees_related_outstanding") + num("caro_iii_loans_related_outstanding")
        cl = num("contingent_liabilities_consolidated")
        score, reason = fr7(f)
        rows.append(dict(
            id=cid, fy="FY26", auditor=f.get("auditor"), opinion=f.get("opinion"),
            emphasis_of_matter=f.get("emphasis_of_matter"), kam=f.get("kam"),
            audit_trail_exception=f.get("audit_trail_exception"),
            rpt_exposure_cr=round(rpt, 2), net_worth_cr=nw, FR5_rpt_intensity=round(rpt / nw, 4) if nw else None,
            contingent_liabilities_cr=cl, FR6_contingent_to_nw=round(cl / nw, 4) if nw else None,
            FR7_audit_signal=score, FR7_reason=reason,
            KO1_modified_opinion=score == 100, KO5_auditor_resignation=False,
            KO4_review="yes" if "chargesheet" in str(f.get("emphasis_of_matter", "")).lower() else "no",
            loans_on_demand_pct_related=num("caro_iii_loans_on_demand_pct_related"),
            disputed_statutory_dues_cr=num("caro_vii_disputed_dues"),
            fields_human_verified=int((g["human_verified"] == "yes").sum()), fields_total=len(g)))
    return pd.DataFrame(rows)


def run() -> dict:
    df = build(load_register())
    df.to_csv(OUT, index=False)
    snapshot().round(6).to_csv(SNAP, index=False)
    note = "; ".join(f"{r.id}: FR5 {r.FR5_rpt_intensity:.0%}, FR6 {r.FR6_contingent_to_nw:.0%}, FR7 {r.FR7_audit_signal}"
                     for r in df.itertuples())
    return ok("disclosure", rows=len(df), note=note)



# ------------------------------------------------------------------------------------------------ Phase 4 snapshot
SNAP = config.PROCESSED_DIR / "indicators_phase4.csv"
ANNUAL_MAP = {  # code -> (file, column, scale)
    "EQ1": ("analysis_annual", "cfo_pat_3y", 1), "EQ2": ("analysis_annual", "sloan_accruals", 1),
    "EQ3": ("models_annual", "benD_M", 1), "EQ4": ("analysis_annual", "non_op_share_pbt", 1),
    "CF1": ("analysis_annual", "cfo_ebitda_3y", 1), "CF2": ("analysis_annual", "fcf_margin", 1),
    "CF3": ("analysis_annual", "ccc_incl_ca", 1), "CF4": ("analysis_annual", "delta_nwc_days", 1),
    "CF5": ("analysis_annual", "cfo_cov_5y", 1), "LS1": ("analysis_annual", "nd_ebitda", 1),
    "LS2": ("analysis_annual", "icr_ebit", 1), "LS3": ("analysis_annual", "cash_dscr", 1),
    "LS4": ("models_annual", "altD_Z", 1), "LS5": ("models_annual", "ohlD_P", 1), "LS6": ("models_annual", "pioD_F", 1),
    "FR1": ("panel_annual", "rec_stretch_pp", 100), "FR2": ("models_annual", "mon_C", 1), "FR3": ("models_annual", "dec_F", 1),
}


def abs_score(code: str, v: float) -> float | None:
    spec = config.indicator_specs()[code]
    if v is None or pd.isna(v):
        return None
    good, bad = float(spec["good"]), float(spec["bad"])
    return float(min(100.0, max(0.0, (v - good) / (bad - good) * 100.0)))


def snapshot(fy: str = "FY26") -> pd.DataFrame:
    P = config.PROCESSED_DIR
    frames = {n: pd.read_csv(P / f"{n}.csv") for n in {f for f, _, _ in ANNUAL_MAP.values()}}
    disc = pd.read_csv(OUT).set_index("id")
    bf = pd.read_csv(P / "benford_summary.csv")
    bf = bf[bf["scope"].str.startswith("pooled FY")].set_index("id")
    rows = []
    for cid in config.company_ids():
        for code, (f, col, scale) in ANNUAL_MAP.items():
            d = frames[f]
            v = d[(d["id"] == cid) & (d["fy"] == fy)][col]
            val = float(v.iloc[0]) / scale if len(v) and pd.notna(v.iloc[0]) else None
            rows.append(dict(id=cid, code=code, fy=fy, value=val, source=f"{f}.{col}"))
        rows.append(dict(id=cid, code="FR4", fy="FY22-FY26", value=float(bf.loc[cid, "mad"]),
                         source="benford_summary.mad (pooled; see mad_excess)"))
        for code, col in [("FR5", "FR5_rpt_intensity"), ("FR6", "FR6_contingent_to_nw"), ("FR7", "FR7_audit_signal")]:
            rows.append(dict(id=cid, code=code, fy=fy, value=float(disc.loc[cid, col]), source=f"disclosure_flags.{col}"))
    s = pd.DataFrame(rows)
    s["abs_score"] = [abs_score(c, v) for c, v in zip(s["code"], s["value"], strict=True)]
    return s


def main() -> None:  # pragma: no cover
    print(run())


if __name__ == "__main__":  # pragma: no cover
    main()
