"""Ratio suite, horizontal/vertical, cash-flow and earnings-quality analysis (Tracker steps 4.1-4.4).

Inputs  data/processed/panel_annual.csv, panel_quarterly.csv (Phase 3)
Outputs (data/processed/):
  analysis_annual.csv     one row per company-year: common-size statements, growth (YoY, 3/5-yr CAGR),
                          the credit ratio suite, cash-flow analysis and earnings-quality measures
  analysis_quarterly.csv  QoQ and YoY growth, TTM margins and coverage per company-quarter
  analysis_flags.csv      rule-based discontinuity and divergence flags (threshold stated on every row)
  profit_bridge.csv       PBT split into core operating profit, ordinary other income and exceptional items

Conventions: Rs crore; FYxx = year ending 31 March 20xx; ratios on the filed-results basis (rules A7/A7b).
Averages use opening and closing balances. A ratio is left blank (NaN) when its denominator is zero, negative
where a negative is meaningless (equity, PBT), or when an input is missing.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from ._stage import ok

OUT = config.PROCESSED_DIR

PL_LINES = ["opex", "ebitda", "other_income_reported", "interest", "depreciation", "pbt", "pat"]
BS_LINES = ["fixed_assets", "cwip", "investments", "other_assets", "net_worth", "borrowings", "other_liabilities"]
DETAIL_BS = ["rec_incl_ca", "rec_noncurrent", "inventory", "cash_and_sti", "contract_liabilities", "trade_payables"]
GROWTH = ["revenue", "ebitda", "pat", "cfo", "total_assets", "borrowings", "net_worth", "rec_incl_ca"]
CAGR = ["revenue", "ebitda", "pat", "total_assets", "borrowings", "net_worth"]

# Flag thresholds (stated in the output so every flag is auditable)
TH_YOY = 0.50          # |YoY| >= 50% on a core line
TH_CS_SHIFT = 10.0     # common-size share moves >= 10 percentage points in a year
TH_DIVERGE = 0.50      # 3-yr CFO/PAT below 0.5 while PAT is positive
TH_EXC = 0.25          # exceptional items >= 25% of PBT


def _div(a, b):
    a, b = pd.Series(a, dtype=float), pd.Series(b, dtype=float)
    out = a / b
    return out.where(b.abs() > 1e-9)


def _pos(s):
    return s.where(s > 0)


def load_panel() -> pd.DataFrame:
    p = pd.read_csv(OUT / "panel_annual.csv")
    return p.sort_values(["id", "period"]).reset_index(drop=True)


def build_annual(p: pd.DataFrame) -> pd.DataFrame:
    g = p.groupby("id")
    lag = lambda c, k=1: g[c].shift(k)  # noqa: E731
    avg = lambda c: (p[c] + lag(c)) / 2  # noqa: E731
    rev = p["revenue"]
    a = p[["id", "period", "fy", "has_detail"]].copy()

    # ---- 4.1 vertical (common-size) analysis
    for c in PL_LINES:
        a[f"cs_{c}_pct_rev"] = _div(p[c], rev) * 100
    for c in BS_LINES:
        a[f"cs_{c}_pct_ta"] = _div(p[c], p["total_assets"]) * 100
    for c in DETAIL_BS:
        a[f"cs_{c}_pct_ta"] = _div(p[c], p["total_assets"]) * 100

    # ---- 4.1 horizontal analysis
    for c in GROWTH:
        prev = lag(c)
        a[f"yoy_{c}"] = _div(p[c] - prev, prev.abs())
    for c in CAGR:
        for n in (3, 5):
            base = lag(c, n)
            ok_ = (p[c] > 0) & (base > 0)
            a[f"cagr{n}_{c}"] = np.where(ok_, (p[c] / base) ** (1 / n) - 1, np.nan)

    # ---- 4.2 credit ratio suite
    ca, cl = p["current_assets"], p["current_liabilities"]
    a["current_ratio"] = _div(ca, cl)
    a["quick_ratio"] = _div(ca - p["inventory"].fillna(0).where(p["has_detail"]), cl)
    a["cash_ratio"] = _div(p["cash_and_sti"], cl)
    nw = _pos(p["net_worth"])
    a["debt_equity"] = _div(p["borrowings"], nw)
    a["debt_equity_incl_leases"] = _div(p["total_debt_incl_leases"], nw)
    a["debt_to_assets"] = _div(p["borrowings"], p["total_assets"])
    a["tol_tnw"] = _div(p["total_assets"] - p["net_worth"], nw)
    a["nd_ebitda"] = p["nd_ebitda"]
    a["icr_ebitda"] = p["icr"]
    a["icr_ebit"] = p["icr_ebit"]
    a["cash_dscr"] = p["cash_dscr"]
    a["cfo_interest_cover"] = _div(p["cfo"] + p["interest_paid"], p["interest_paid"])
    a["dso_incl_ca"], a["dio"], a["dpo"], a["ccc_incl_ca"] = p["dso_incl_ca"], p["dio"], p["dpo"], p["ccc_incl_ca"]
    a["dso_trade_screener"] = p["debtor_days_trade"]
    cogs_direct = p["cogs_sa"] + p["other_opex_sa"]              # direct project costs (A8)
    a["dio_cogs"] = _div(p["inventory"], cogs_direct) * 365
    a["dpo_cogs"] = _div(p["trade_payables"], cogs_direct) * 365
    a["nwc_days"], a["delta_nwc_days"] = p["nwc_days"], p["delta_nwc_days"]
    a["asset_turnover"] = _div(rev, avg("total_assets"))
    a["fixed_asset_turnover"] = _div(rev, (p["fixed_assets"] + p["cwip"] + lag("fixed_assets") + lag("cwip")) / 2)
    a["ebitda_margin"] = _div(p["ebitda"], rev)
    a["ebit_margin"] = _div(p["ebit"], rev)
    a["pat_margin"] = _div(p["pat"], rev)
    a["contribution_margin"] = _div(rev - cogs_direct, rev)
    ce = p["net_worth"] + p["borrowings"]
    avg_ce = (ce + g["net_worth"].shift(1) + g["borrowings"].shift(1)) / 2
    a["capital_turnover"] = _div(rev, avg_ce)
    a["roce"] = _div(p["ebit"], avg_ce)                          # = ebit_margin x capital_turnover
    a["roa"] = _div(p["pat"], avg("total_assets"))
    avg_nw = _pos((p["net_worth"] + lag("net_worth")) / 2)
    a["roe"] = _div(p["pat"], avg_nw)
    a["equity_multiplier"] = _div(avg("total_assets"), avg_nw)   # DuPont: roe = pat_margin x asset_turnover x EM

    # ---- 4.3 cash-flow analysis
    a["cfo"], a["ebitda"], a["pat"] = p["cfo"], p["ebitda"], p["pat"]
    a["cfo_ebitda"], a["cfo_pat"] = p["cfo_ebitda"], p["cfo_pat"]
    a["cfo_ebitda_3y"], a["cfo_pat_3y"] = p["cfo_ebitda_3y"], p["cfo_pat_3y"]
    a["capex_net"], a["fcf"], a["fcf_margin"] = p["capex_net"], p["fcf"], p["fcf_margin"]
    a["fcf_screener"] = p["cfo"] + p["cfi"]                         # all years: CFO + CFI (incl. investments)
    a["tax_paid"] = p["tax_paid"]
    a["wc_change_cf"] = p["change_in_wc_cf"]
    # EBITDA -> CFO bridge: EBITDA - tax paid + working-capital change (cash-flow statement) + other = CFO
    a["bridge_other"] = p["cfo"] - (p["ebitda"] - p["tax_paid"] + p["change_in_wc_cf"])
    a["cfo_cov_5y"] = g["cfo"].transform(lambda s: s.rolling(5, min_periods=5).std(ddof=1)
                                          / s.rolling(5, min_periods=5).mean().abs())
    a["cum3_pat"] = g["pat"].transform(lambda s: s.rolling(3, min_periods=3).sum())
    a["cum3_pat_minus_cfo"] = g["pat"].transform(lambda s: s.rolling(3, min_periods=3).sum()) \
        - g["cfo"].transform(lambda s: s.rolling(3, min_periods=3).sum())

    # ---- 4.4 earnings quality
    a["sloan_accruals"], a["sloan_accruals_total"] = p["sloan_accruals"], p["sloan_accruals_total"]
    a["non_op_share_pbt"], a["exceptional_share_pbt"] = p["non_op_share_pbt"], p["exceptional_share_pbt"]
    a["exceptional_items"], a["exceptional_source"] = p["exceptional_items"], p["exceptional_source"]
    a["core_operating_pbt"] = p["ebitda"] - p["depreciation"] - p["interest"]
    a["other_income_ordinary"] = p["other_income_reported"] - p["exceptional_items"].fillna(0)
    a["core_share_pbt"] = _div(a["core_operating_pbt"], _pos(p["pbt"]))
    a["pbt"] = p["pbt"]
    return a


def build_bridge(p: pd.DataFrame) -> pd.DataFrame:
    """PBT = core operating PBT (EBITDA - D&A - finance cost) + ordinary other income + exceptional items."""
    b = p[["id", "fy", "has_detail", "exceptional_source"]].copy()
    b["ebitda"], b["depreciation"], b["interest"] = p["ebitda"], p["depreciation"], p["interest"]
    b["core_operating_pbt"] = p["ebitda"] - p["depreciation"] - p["interest"]
    b["exceptional_items"] = p["exceptional_items"]
    b["other_income_ordinary"] = p["other_income_reported"] - p["exceptional_items"]
    b["pbt"] = p["pbt"]
    b["check_sum"] = b["core_operating_pbt"] + b["other_income_ordinary"] + b["exceptional_items"] - b["pbt"]
    return b[b["exceptional_items"].notna()].reset_index(drop=True)


def build_quarterly() -> pd.DataFrame:
    q = pd.read_csv(OUT / "panel_quarterly.csv").sort_values(["id", "period"]).reset_index(drop=True)
    g = q.groupby("id")
    out = q[["id", "period", "quarter"]].copy()
    for c in ["revenue", "ebitda", "pat"]:
        out[f"qoq_{c}"] = _div(q[c] - g[c].shift(1), g[c].shift(1).abs())
        out[f"yoy_{c}"] = _div(q[c] - g[c].shift(4), g[c].shift(4).abs())
    out["ebitda_margin_q"] = _div(q["ebitda"], q["revenue"])
    out["ebitda_margin_ttm"] = _div(q["ebitda_ttm"], q["revenue_ttm"])
    out["icr_ebit_ttm"] = _div(q["ebitda_ttm"] - q["depreciation_ttm"], q["interest_ttm"])
    out["other_income_share_pbt_ttm"] = _div(q["other_income_reported_ttm"], _pos(q["pbt_ttm"]))
    return out


def build_flags(a: pd.DataFrame, p: pd.DataFrame) -> pd.DataFrame:
    rows = []
    g = a.groupby("id")

    def add(r, kind, metric, value, threshold, note):
        rows.append(dict(id=r["id"], fy=r["fy"], flag=kind, metric=metric, value=round(float(value), 4),
                         threshold=threshold, note=note))

    for _, r in a.iterrows():
        for c in ["revenue", "ebitda", "borrowings", "total_assets"]:
            v = r[f"yoy_{c}"]
            if pd.notna(v) and abs(v) >= TH_YOY:
                add(r, "discontinuity", f"yoy_{c}", v, f"|YoY| >= {TH_YOY:.0%}", "Large year-on-year change: check for "
                    "acquisition, disposal, deconsolidation or reclassification before comparing ratios across the break")
    for cid, gg in g:
        gg = gg.reset_index(drop=True)
        for c in [x for x in a.columns if x.startswith("cs_") and x.endswith("_pct_ta")]:
            d = gg[c].diff()
            for i in d.index[d.abs() >= TH_CS_SHIFT]:
                add(gg.loc[i], "discontinuity", f"shift_{c}", d[i], f"|change| >= {TH_CS_SHIFT:.0f} pp of total assets",
                    "Balance-sheet mix moved sharply in one year")
        for c in ["pat", "cfo"]:
            s = p.loc[p["id"] == cid, c].reset_index(drop=True)
            for i in range(1, len(s)):
                if pd.notna(s[i]) and pd.notna(s[i - 1]) and np.sign(s[i]) != np.sign(s[i - 1]) and s[i - 1] != 0:
                    add(gg.loc[i], "sign change", c, s[i], "sign differs from prior year", f"{c.upper()} changed sign")
    for _, r in a.iterrows():
        pat3 = r["cum3_pat_minus_cfo"]
        if pd.notna(r["cfo_pat_3y"]) and r["cfo_pat_3y"] < TH_DIVERGE and pd.notna(pat3) \
                and r["cum3_pat"] > 0:
            add(r, "cash-profit divergence", "cfo_pat_3y", r["cfo_pat_3y"], f"< {TH_DIVERGE} with 3-yr PAT > 0",
                "Three-year operating cash covers less than half of reported profit")
        if pd.notna(r["exceptional_share_pbt"]) and r["exceptional_share_pbt"] >= TH_EXC:
            add(r, "one-off dependence", "exceptional_share_pbt", r["exceptional_share_pbt"], f">= {TH_EXC:.0%} of PBT",
                "A quarter or more of PBT comes from exceptional items")
        if pd.notna(r["core_operating_pbt"]) and r["core_operating_pbt"] < 0 < r["pbt"]:
            add(r, "one-off dependence", "core_operating_pbt", r["core_operating_pbt"], "< 0 while PBT > 0",
                "Operations do not cover finance cost; profit rests on other income")
    return pd.DataFrame(rows)


def run() -> dict:
    p = load_panel()
    a = build_annual(p)
    q = build_quarterly()
    f = build_flags(a, p)
    b = build_bridge(p)
    a.round(6).to_csv(OUT / "analysis_annual.csv", index=False)
    q.round(6).to_csv(OUT / "analysis_quarterly.csv", index=False)
    f.to_csv(OUT / "analysis_flags.csv", index=False)
    b.round(4).to_csv(OUT / "profit_bridge.csv", index=False)
    return ok("ratios", rows=len(a), note=f"{len(a)} company-years, {len(f)} flags, bridge rows {len(b)}")


def main() -> None:  # pragma: no cover
    print(run())


if __name__ == "__main__":  # pragma: no cover
    main()
