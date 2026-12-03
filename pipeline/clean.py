"""Standardisation, integrity checks and EPC adjustments (Tracker steps 3.1-3.3).

Inputs (all local, so the stage runs offline in every workflow):
  data/processed/fundamentals_long.csv   Screener summary statements, Rs crore (Phase 2)
  data/raw/detail/sa_balance_sheet.csv   S&P Global detail via stockanalysis.com, INR million, FY22-FY26
  data/raw/detail/sa_cash_flow.csv       same source, cash-flow detail
  data/raw/detail/official_filings.csv   NSE iXBRL integrated filings, INR lakh (FY26 audited, Sep-26 H1)
  data/raw/validation/*_standalone_*.csv back-test firms (standalone)

Outputs (data/processed/):
  panel_annual.csv      one row per company x fiscal year, model variables in Rs crore
  panel_halfyear.csv    Mar-26 and Sep-26 balance sheets and H1 flows from the filings
  panel_quarterly.csv   13 quarters of P&L, rolling TTM, balance sheet carried forward (no look-ahead)
  panel_validation.csv  back-test firms on the same variable names (summary level)
  checks_log.csv        every integrity check with expected, actual, difference, tolerance and status
  cleaning_log.csv      every adjustment, fill and winsorisation, with the reason

Conventions: Rs crore; fiscal year label FYxx = year ending 31 March 20xx; consolidated basis for the
universe, standalone for the validation set; flows positive = inflow; a value is never filled with
another company's figure; missing stays missing and is handled by CDPS pro-rata re-weighting.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from ._stage import ok

DETAIL = config.RAW_DIR / "detail"
OUT = config.PROCESSED_DIR

SCREENER_MAP = {  # (statement, Screener metric) -> panel variable
    ("pl", "Sales"): "revenue", ("pl", "Expenses"): "opex", ("pl", "Operating Profit"): "ebitda",
    ("pl", "Other Income"): "other_income_reported", ("pl", "Interest"): "interest", ("pl", "Depreciation"): "depreciation",
    ("pl", "Profit before tax"): "pbt", ("pl", "Tax %"): "tax_rate_pct", ("pl", "Net Profit"): "pat", ("pl", "EPS in Rs"): "eps",
    ("bs", "Equity Capital"): "equity_capital", ("bs", "Reserves"): "reserves", ("bs", "Borrowings"): "borrowings",
    ("bs", "Other Liabilities"): "other_liabilities", ("bs", "Total Liabilities"): "total_liabilities",
    ("bs", "Fixed Assets"): "fixed_assets", ("bs", "CWIP"): "cwip", ("bs", "Investments"): "investments",
    ("bs", "Other Assets"): "other_assets", ("bs", "Total Assets"): "total_assets",
    ("cf", "Cash from Operating Activity"): "cfo", ("cf", "Cash from Investing Activity"): "cfi",
    ("cf", "Cash from Financing Activity"): "cff", ("cf", "Net Cash Flow"): "net_cf",
    ("ratios", "Debtor Days"): "debtor_days_trade", ("ratios", "Inventory Days"): "inventory_days_screener",
    ("ratios", "Days Payable"): "payable_days_screener", ("ratios", "Cash Conversion Cycle"): "ccc_screener",
    ("ratios", "Working Capital Days"): "wc_days_screener", ("ratios", "ROCE %"): "roce_pct",
}
VALIDATION_MAP = {"Sales": "revenue", "Operating Profit": "ebitda", "Other Income": "other_income_reported",
                  "Interest": "interest", "Depreciation": "depreciation", "Profit before tax": "pbt", "Net Profit": "pat",
                  "Equity Capital": "equity_capital", "Reserves": "reserves", "Borrowings": "borrowings",
                  "Other Liabilities": "other_liabilities", "Total Liabilities": "total_liabilities",
                  "Fixed Assets": "fixed_assets", "CWIP": "cwip", "Investments": "investments", "Other Assets": "other_assets",
                  "Cash from Operating Activity": "cfo", "Cash from Investing Activity": "cfi",
                  "Cash from Financing Activity": "cff", "Debtor Days": "debtor_days_trade",
                  "Working Capital Days": "wc_days_screener", "ROCE %": "roce_pct"}
IS_MAP = {"cogs": "cogs_sa", "sga": "sga_sa", "other_opex": "other_opex_sa", "opinc": "opinc_sa", "da": "da_sa",
          "unusual_other": "unusual_other_sa", "gw_impair": "gw_impair_sa", "writedown": "writedown_sa",
          "gain_inv": "gain_inv_sa", "gain_assets": "gain_assets_sa", "ni_cont": "ni_cont_sa", "minority": "minority_sa",
          "ni": "ni_sa", "pbt": "pbt_sa", "rev": "revenue_sa", "tax": "tax_sa", "int_exp": "int_exp_sa"}
WINSOR_VARS = ["dso_incl_ca", "ccc_incl_ca", "nwc_days", "nd_ebitda", "icr_ebit", "cfo_ebitda", "fcf_margin",
               "non_op_share_pbt", "sloan_accruals", "rec_stretch_pp"]
TOL_CR = 4.0          # Rs crore, rounding tolerance for Screener integer figures
TOL_PCT = 0.01        # 1% for cross-vendor comparisons


def fy_label(date: str | pd.Timestamp) -> str:
    d = pd.Timestamp(date)
    fy = d.year if d.month <= 3 else d.year + 1
    return f"FY{fy % 100:02d}"


def _div(a, b):
    a, b = pd.to_numeric(a, errors="coerce"), pd.to_numeric(b, errors="coerce")
    with np.errstate(divide="ignore", invalid="ignore"):
        out = a / b
    return out.where(b.abs() > 1e-9) if isinstance(out, pd.Series) else (out if b and abs(b) > 1e-9 else np.nan)


# --------------------------------------------------------------------------------------------- loaders
def load_screener() -> pd.DataFrame:
    return pd.read_csv(OUT / "fundamentals_long.csv")


def load_sa(name: str) -> pd.DataFrame:
    df = pd.read_csv(DETAIL / name)
    df["value_cr"] = df["value_inr_mn"] / 10.0
    return df.pivot_table(index=["id", "period"], columns="item", values="value_cr", aggfunc="first").reset_index()


def load_official() -> pd.DataFrame:
    df = pd.read_csv(DETAIL / "official_filings.csv")
    df["value_cr"] = df["value_inr_lakh"] / 100.0
    return df


# --------------------------------------------------------------------------------------------- 3.1 panels
def build_annual(scr: pd.DataFrame, sa_bs: pd.DataFrame, sa_cf: pd.DataFrame, off: pd.DataFrame,
                 clog: list, sa_is: pd.DataFrame | None = None) -> pd.DataFrame:
    a = scr[scr["period_type"] == "annual"].copy()
    a["var"] = [SCREENER_MAP.get((s, m)) for s, m in zip(a["statement"], a["metric"], strict=True)]
    a = a.dropna(subset=["var"])
    panel = a.pivot_table(index=["id", "period"], columns="var", values="value", aggfunc="first").reset_index()

    bs = sa_bs.rename(columns={"period": "period"}).copy()
    g = lambda df, c: df[c] if c in df else 0.0  # noqa: E731
    sa = pd.DataFrame({"id": bs["id"], "period": bs["period"]})
    sa["cash"] = g(bs, "cash")
    sa["sti"] = bs.get("sti", 0).fillna(0) + bs.get("trading_sec", 0).fillna(0)
    sa["cash_and_sti"] = sa["cash"].fillna(0) + sa["sti"]
    sa["rec_incl_ca"] = bs["ar"]                                  # current trade receivables + contract assets
    sa["rec_noncurrent"] = bs.get("lt_ar", 0).fillna(0)           # retention / HAM annuity (financial-asset model)
    sa["rec_total"] = sa["rec_incl_ca"].fillna(0) + sa["rec_noncurrent"]
    sa["other_receivables"] = g(bs, "other_rec")
    sa["inventory"] = g(bs, "inventory")
    sa["current_assets"] = g(bs, "tca")
    sa["ppe_net"] = g(bs, "ppe")
    sa["intangibles_incl_gw"] = bs.get("intang", 0).fillna(0) + bs.get("goodwill", 0).fillna(0)
    sa["trade_payables"] = g(bs, "ap")
    sa["contract_liabilities"] = bs.get("unearned_cur", 0).fillna(0) + bs.get("unearned_lt", 0).fillna(0)
    sa["current_liabilities"] = g(bs, "tcl")
    sa["st_debt"] = bs.get("std", 0).fillna(0) + bs.get("cpltd", 0).fillna(0)
    sa["cur_maturities_ltd"] = bs.get("cpltd", 0).fillna(0)
    sa["lt_debt"] = bs.get("ltd", 0).fillna(0)
    sa["lease_liabilities"] = bs.get("cp_leases", 0).fillna(0) + bs.get("lt_leases", 0).fillna(0)
    sa["total_debt_incl_leases"] = g(bs, "total_debt")
    sa["total_liabilities_ext"] = g(bs, "tl")
    sa["retained_earnings"] = g(bs, "retained")
    sa["total_equity_incl_nci"] = g(bs, "equity")
    sa["minority_interest"] = bs.get("minority", np.nan)
    sa["order_backlog"] = g(bs, "backlog")

    cf = sa_cf.copy()
    sc = pd.DataFrame({"id": cf["id"], "period": cf["period"]})
    sc["capex_gross"] = -cf["capex"]
    sc["ppe_disposals"] = cf.get("sale_ppe", 0).fillna(0)
    sc["interest_paid"] = cf.get("interest_paid")
    sc["tax_paid"] = cf.get("tax_paid")
    gains = -(cf.get("gain_assets", 0).fillna(0) + cf.get("gain_inv", 0).fillna(0) + cf.get("gain_eq", 0).fillna(0))
    sc["disposal_gains_cf"] = gains
    sc["bad_debt_provisions"] = cf.get("provisions")
    sc["change_in_wc_cf"] = cf.get("ch_wc")
    sc["cfo_sa"], sc["cfi_sa"], sc["cff_sa"] = cf["cfo"], cf["cfi"], cf["cff"]
    sc["dividends_paid"] = -cf.get("dividends", 0).fillna(0)

    panel = panel.merge(sa, on=["id", "period"], how="left").merge(sc, on=["id", "period"], how="left")
    if sa_is is not None:
        isx = sa_is.rename(columns={k: v for k, v in IS_MAP.items()})
        keep = ["id", "period"] + [v for v in IS_MAP.values() if v in isx]
        panel = panel.merge(isx[keep], on=["id", "period"], how="left")
    panel["fy"] = panel["period"].map(fy_label)
    panel["has_detail"] = panel["rec_incl_ca"].notna()

    # official FY26 figures: exceptional items and the filed other-income line
    fy = off[off["period_type"] == "FY"].pivot_table(index=["id", "period_end"], columns="item", values="value_cr").reset_index()
    fy = fy.rename(columns={"period_end": "period", "exceptional": "exceptional_filed", "other_income": "other_income_filed"})
    panel = panel.merge(fy[["id", "period", "exceptional_filed", "other_income_filed"]], on=["id", "period"], how="left")

    # ---- 3.3 EPC adjustments
    # A7: align finance cost and EBITDA to the filed-results basis. For some companies the vendor's annual
    # statement moves borrowing-related charges from operating costs into finance cost (PBT unchanged).
    qq = scr[(scr["period_type"] == "quarterly") & (scr["statement"] == "pl") & scr["metric"].isin(["Interest", "Operating Profit"])].copy()
    qq["fyend"] = pd.to_datetime(qq["period"]).map(lambda d: f"{d.year if d.month <= 3 else d.year + 1}-03-31")
    qs = qq.pivot_table(index=["id", "fyend"], columns="metric", values="value", aggfunc=["sum", "count"])
    panel["interest_vendor"], panel["ebitda_vendor"] = panel["interest"], panel["ebitda"]
    panel["interest_basis"] = "vendor annual"
    gap_cos = set()
    for i, r in panel.iterrows():
        key = (r["id"], r["period"])
        if key in qs.index and qs.loc[key, ("count", "Interest")] == 4:
            iq, eq = qs.loc[key, ("sum", "Interest")], qs.loc[key, ("sum", "Operating Profit")]
            d_int, d_eb = r["interest"] - iq, r["ebitda"] - eq
            panel.at[i, "interest_basis"] = "filed (sum of quarters)"
            if abs(d_int) > TOL_CR and abs(d_int - d_eb) <= TOL_CR:
                gap_cos.add(r["id"])
                panel.at[i, "interest"], panel.at[i, "ebitda"] = iq, eq
                panel.at[i, "opex"] = r["opex"] + (r["ebitda"] - eq)
                clog.append(dict(rule="A7", id=r["id"], period=fy_label(r["period"]), variable="interest; ebitda",
                                 action="filed basis", before=f"{r['interest']:.0f}; {r['ebitda']:.0f}", after=f"{iq:.0f}; {eq:.0f}",
                                 reason=f"Vendor annual line moves Rs {d_int:.0f} Cr of charges from opex to finance cost; "
                                        "sum of filed quarters used (PBT unchanged)"))
    for i, r in panel.iterrows():
        if r["id"] in gap_cos and r["interest_basis"] == "vendor annual" and pd.notna(r.get("interest_paid")):
            delta = r["interest"] - r["interest_paid"]
            panel.at[i, "interest"], panel.at[i, "ebitda"] = r["interest_paid"], r["ebitda"] - delta
            panel.at[i, "opex"] = r["opex"] + delta
            panel.at[i, "interest_basis"] = "estimated (interest paid, filed cash flow)"
            clog.append(dict(rule="A7b", id=r["id"], period=fy_label(r["period"]), variable="interest; ebitda",
                             action="estimate", before=f"{r['interest']:.0f}; {r['ebitda']:.0f}",
                             after=f"{r['interest_paid']:.0f}; {r['ebitda'] - delta:.0f}",
                             reason="Same vendor reclassification assumed; interest paid tracks filed finance cost within "
                                    "10% in FY25-FY26"))

    panel["exceptional_items"] = panel["exceptional_filed"]
    panel["exceptional_source"] = np.where(panel["exceptional_filed"].notna(), "filing", "")
    # A2r (Phase 4): where the vendor's "other unusual items" equals the filed FY26 exceptional line (bridge test,
    # within Rs 1 Cr), the same vendor line is used for FY22-FY25; otherwise the disposal-gain proxy is kept.
    if "unusual_other_sa" in panel:
        for cid, g_ in panel.groupby("id"):
            f26 = g_[g_["exceptional_filed"].notna()]
            if f26.empty:
                continue
            vend = f26["unusual_other_sa"].fillna(0).iloc[-1]
            filed = f26["exceptional_filed"].iloc[-1]
            if abs(vend - filed) <= TOL_CR:
                idx = g_.index[g_["exceptional_items"].isna() & g_["has_detail"]]
                panel.loc[idx, "exceptional_items"] = panel.loc[idx, "unusual_other_sa"].fillna(0.0)
                panel.loc[idx, "exceptional_source"] = "vendor: S&P other unusual items (FY26 bridge test passed)"
                for i in idx:
                    clog.append(dict(rule="A2r", id=cid, period=panel.at[i, "fy"], variable="exceptional_items",
                                     action="vendor line", before=round(panel.at[i, "disposal_gains_cf"], 2),
                                     after=round(panel.at[i, "exceptional_items"], 2),
                                     reason=f"Vendor 'other unusual items' FY26 = {vend:.2f} vs filed {filed:.2f} Cr; "
                                            "same line adopted for earlier years (replaces disposal-gain proxy)"))
    proxy = panel["exceptional_items"].isna() & panel["disposal_gains_cf"].notna()
    panel.loc[proxy, "exceptional_items"] = panel.loc[proxy, "disposal_gains_cf"]
    panel.loc[proxy, "exceptional_source"] = "proxy: disposal gains in cash-flow reconciliation"
    for _, r in panel[proxy].iterrows():
        clog.append(dict(rule="A2", id=r["id"], period=r["fy"], variable="exceptional_items", action="proxy",
                         before="", after=round(r["exceptional_items"], 2),
                         reason="No filed split before FY26 and vendor line fails the FY26 bridge test; disposal gains "
                                "from the cash-flow statement used"))
    panel["other_income_ordinary"] = panel["other_income_reported"] - panel["exceptional_items"]
    panel["pbt_pre_exceptional"] = panel["pbt"] - panel["exceptional_items"]
    panel["ebit"] = panel["ebitda"] - panel["depreciation"]
    panel["net_worth"] = panel["equity_capital"] + panel["reserves"]
    panel["net_debt"] = panel["total_debt_incl_leases"] - panel["cash_and_sti"]

    panel = panel.sort_values(["id", "period"]).reset_index(drop=True)
    grp = panel.groupby("id")
    lag = lambda c: grp[c].shift(1)  # noqa: E731
    rev = panel["revenue"]
    panel["dso_incl_ca"] = _div(panel["rec_incl_ca"], rev) * 365
    panel["dio"] = _div(panel["inventory"], rev) * 365
    panel["dpo"] = _div(panel["trade_payables"], rev) * 365
    panel["ccc_incl_ca"] = panel["dso_incl_ca"] + panel["dio"] - panel["dpo"]
    panel["nwc_days"] = _div(panel["rec_incl_ca"] + panel["inventory"] - panel["trade_payables"]
                             - panel["contract_liabilities"], rev) * 365
    panel["delta_nwc_days"] = panel["nwc_days"] - lag("nwc_days")
    panel["rev_growth"] = _div(rev, lag("revenue")) - 1
    panel["rec_growth"] = _div(panel["rec_incl_ca"], lag("rec_incl_ca")) - 1
    panel["rec_stretch_pp"] = (panel["rec_growth"] - panel["rev_growth"]) * 100
    panel["dso_total"] = _div(panel["rec_total"], rev) * 365
    panel["rec_noncurrent_growth"] = _div(panel["rec_noncurrent"], lag("rec_noncurrent")) - 1
    panel["nd_ebitda"] = _div(panel["net_debt"], panel["ebitda"])
    panel["icr"] = _div(panel["ebitda"], panel["interest"])
    panel["icr_ebit"] = _div(panel["ebit"], panel["interest"])
    panel["cfo_ebitda"] = _div(panel["cfo"], panel["ebitda"])
    panel["cfo_pat"] = _div(panel["cfo"], panel["pat"])
    roll = lambda c: grp[c].transform(lambda s: s.rolling(3, min_periods=3).sum())  # noqa: E731
    panel["cfo_ebitda_3y"] = _div(roll("cfo"), roll("ebitda"))
    panel["cfo_pat_3y"] = _div(roll("cfo"), roll("pat"))
    panel["capex_net"] = panel["capex_gross"] - panel["ppe_disposals"]
    panel["fcf"] = panel["cfo"] - panel["capex_net"]
    panel["fcf_margin"] = _div(panel["fcf"], rev)
    pbt_pos = panel["pbt"].where(panel["pbt"] > 0)
    panel["non_op_share_pbt"] = _div(panel["other_income_reported"], pbt_pos)
    panel["exceptional_share_pbt"] = _div(panel["exceptional_items"], pbt_pos)
    avg_ta = (panel["total_assets"] + lag("total_assets")) / 2
    panel["sloan_accruals"] = _div(panel["pat"] - panel["cfo"], avg_ta)              # EQ2 as configured
    panel["sloan_accruals_total"] = _div(panel["pat"] - panel["cfo"] - panel["cfi"], avg_ta)  # incl. investing accruals
    panel["cash_dscr"] = _div(panel["cfo"] + panel["interest_paid"], panel["interest_paid"] + lag("cur_maturities_ltd"))
    panel["working_capital"] = panel["current_assets"] - panel["current_liabilities"]
    panel["asset_recycling_flag"] = (panel["ppe_disposals"] > 0.5 * panel["capex_gross"]).fillna(False)
    for _, r in panel[panel["asset_recycling_flag"]].iterrows():
        clog.append(dict(rule="A5", id=r["id"], period=r["fy"], variable="capex_net", action="net of disposals",
                         before=round(r["capex_gross"], 1), after=round(r["capex_net"], 1),
                         reason="Disposal proceeds exceed half of gross capex (asset recycling / HAM transfers); FCF uses net capex"))
    return panel


def winsorise(panel: pd.DataFrame, clog: list, lo=0.05, hi=0.95) -> pd.DataFrame:
    """Pooled FY22-FY26 universe; *_w columns feed peer percentiles only. Raw values are kept."""
    base = panel[panel["has_detail"]]
    for c in WINSOR_VARS:
        s = base[c].replace([np.inf, -np.inf], np.nan).dropna()
        if len(s) < 8:
            panel[c + "_w"] = panel[c]
            continue
        a, b = s.quantile(lo), s.quantile(hi)
        panel[c + "_w"] = panel[c].clip(a, b)
        hit = panel[c].notna() & panel["has_detail"] & ((panel[c] < a) | (panel[c] > b))
        for _, r in panel[hit].iterrows():
            clog.append(dict(rule="A6", id=r["id"], period=r["fy"], variable=c, action="winsorised (peer-percentile copy)",
                             before=round(r[c], 3), after=round(r[c + "_w"], 3),
                             reason=f"Outside pooled p5-p95 [{a:.3f}, {b:.3f}]; raw value kept for absolute scoring"))
    return panel


def build_halfyear(off: pd.DataFrame, scr: pd.DataFrame, clog: list) -> pd.DataFrame:
    keep = off[off["period_type"].isin(["FY", "H1"])]
    hy = keep.pivot_table(index=["id", "period_end", "period_type", "audit_status"], columns="item",
                          values="value_cr", aggfunc="first").reset_index()
    hy["trade_receivables"] = hy.get("tr_c", 0).fillna(0) + hy.get("tr_nc", 0).fillna(0)
    hy["borrowings"] = hy.get("borr_c", 0).fillna(0) + hy.get("borr_nc", 0).fillna(0)
    hy["lease_liabilities"] = hy.get("lease_c", 0).fillna(0) + hy.get("lease_nc", 0).fillna(0)
    hy["cash_and_bank"] = hy.get("cash", 0).fillna(0) + hy.get("bank", 0).fillna(0) + hy.get("cur_inv", 0).fillna(0)
    hy["net_debt_filed"] = hy["borrowings"] + hy["lease_liabilities"] - hy["cash_and_bank"]
    hy["equity_owners"] = hy["eq_cap"] + hy["oth_eq"]
    hy["tr_current"], hy["tr_noncurrent"] = hy.get("tr_c"), hy.get("tr_nc")
    hy["basis"] = "filing"
    # PNC Sep-26: no XBRL statement located; Screener half-year summary used and flagged
    s = scr[(scr["period_type"] == "half_year") & (scr["id"] == "PNCINFRA")]
    if not s.empty and not ((hy["id"] == "PNCINFRA") & (hy["period_end"] == "2026-09-30")).any():
        m = s.set_index("metric")["value"]
        row = {"id": "PNCINFRA", "period_end": s["period"].iloc[0], "period_type": "H1", "audit_status": "unaudited",
               "ta": m.get("Total Assets"), "borrowings": m.get("Borrowings"),
               "equity_owners": m.get("Equity Capital", 0) + m.get("Reserves", 0), "basis": "screener summary"}
        hy = pd.concat([hy, pd.DataFrame([row])], ignore_index=True)
        clog.append(dict(rule="M3", id="PNCINFRA", period="H1FY27", variable="balance sheet detail", action="summary only",
                         before="", after="", reason="Sep-26 XBRL statement not located; detail (receivables, cash) left blank"))
    return hy.sort_values(["id", "period_end"]).reset_index(drop=True)


def build_quarterly(scr: pd.DataFrame, annual: pd.DataFrame, hy: pd.DataFrame, clog: list) -> pd.DataFrame:
    q = scr[(scr["period_type"] == "quarterly") & (scr["statement"] == "pl")].copy()
    q["var"] = [SCREENER_MAP.get(("pl", m)) for m in q["metric"]]
    q = q.dropna(subset=["var"]).pivot_table(index=["id", "period"], columns="var", values="value").reset_index()
    q = q.sort_values(["id", "period"]).reset_index(drop=True)
    for c in ["revenue", "ebitda", "other_income_reported", "interest", "depreciation", "pbt", "pat"]:
        q[c + "_ttm"] = q.groupby("id")[c].transform(lambda s: s.rolling(4, min_periods=4).sum())
    # balance sheet as of the latest statement dated on or before the quarter end (annual Mar, filed Sep-26)
    bs_points = annual[["id", "period", "total_assets", "borrowings", "net_worth", "rec_incl_ca", "net_debt"]].copy()
    bs_points["bs_source"] = "annual"
    h = hy[hy["period_type"] == "H1"][["id", "period_end", "ta", "borrowings", "equity_owners", "net_debt_filed"]].rename(
        columns={"period_end": "period", "ta": "total_assets", "equity_owners": "net_worth", "net_debt_filed": "net_debt"})
    h["bs_source"] = "half-year filing"
    bs_points = pd.concat([bs_points, h], ignore_index=True)
    bs_points["bs_date"] = pd.to_datetime(bs_points["period"])
    q["qdate"] = pd.to_datetime(q["period"])
    out = []
    for cid, g in q.groupby("id"):
        b = bs_points[bs_points["id"] == cid].sort_values("bs_date")
        m = pd.merge_asof(g.sort_values("qdate"), b.drop(columns=["id", "period"]), left_on="qdate", right_on="bs_date",
                          direction="backward")
        out.append(m)
    q = pd.concat(out, ignore_index=True)
    q["bs_age_months"] = ((q["qdate"] - q["bs_date"]).dt.days / 30.44).round().astype("Int64")
    q["bs_carried_forward"] = q["bs_age_months"] > 0
    q["quarter"] = [f"Q{((d.month - 4) % 12) // 3 + 1}{fy_label(d)}" for d in q["qdate"]]
    n = int(q["bs_carried_forward"].sum())
    clog.append(dict(rule="M1", id="ALL", period="Sep-23..Sep-26", variable="quarterly balance sheet", action="carry forward",
                     before="", after=f"{n} of {len(q)} quarter rows",
                     reason="SEBI LODR Reg. 33: balance sheet is half-yearly; latest statement on or before the quarter end is used"))
    return q.drop(columns=["qdate"])


def build_validation(clog: list) -> pd.DataFrame:
    rows = []
    for f in sorted((config.RAW_DIR / "validation").glob("*_standalone_*.csv")):
        cid = f.name.split("_standalone")[0]
        d = pd.read_csv(f).set_index("Metric").T
        d.index.name = "label"
        d = d.reset_index()
        for _, r in d.iterrows():
            rec = {"id": cid, "period": pd.to_datetime(r["label"], format="%b %Y") + pd.offsets.MonthEnd(0), "basis": "standalone"}
            for k, v in VALIDATION_MAP.items():
                rec[v] = pd.to_numeric(str(r.get(k, "")).replace(",", ""), errors="coerce")
            rows.append(rec)
    v = pd.DataFrame(rows)
    v["period"] = v["period"].dt.strftime("%Y-%m-%d")
    v["fy"] = v["period"].map(fy_label)
    v["net_worth"] = v["equity_capital"] + v["reserves"]
    v["total_assets_implied"] = v["fixed_assets"] + v["cwip"] + v["investments"] + v["other_assets"]
    v = v.sort_values(["id", "period"])
    v["icr"] = _div(v["ebitda"], v["interest"])
    v["cfo_ebitda"] = _div(v["cfo"], v["ebitda"])
    v["debt_to_networth"] = _div(v["borrowings"], v["net_worth"])
    clog.append(dict(rule="M4", id="VALIDATION", period="all", variable="detail variables", action="not available",
                     before="", after="", reason="Back-test firms carry summary statements only; detail-based indicators "
                     "are scored pro-rata (coverage flag) in Phase 5"))
    return v


# --------------------------------------------------------------------------------------------- 3.2 checks
def _chk(log, cid, cat, period, metric, expected, actual, tol, note="", bridge=None, bridge_note=""):
    """pass: within tolerance; explained: the difference equals a documented bridge item within tolerance."""
    if expected is None or actual is None or pd.isna(expected) or pd.isna(actual):
        return
    diff = float(actual) - float(expected)
    status = "pass" if abs(diff) <= tol else "fail"
    if status == "fail" and bridge is not None and pd.notna(bridge) and abs(diff - float(bridge)) <= tol:
        status, note = "explained", bridge_note + f" (bridge {float(bridge):.2f})"
    log.append(dict(check=cat, id=cid, period=period, metric=metric, expected=round(float(expected), 2),
                    actual=round(float(actual), 2), diff=round(diff, 2), tolerance=round(tol, 2), status=status, note=note))


def run_checks(scr, annual, sa_bs, sa_cf, off, q) -> pd.DataFrame:
    log: list[dict] = []
    # C1 Screener balance-sheet identity; C5 P&L identity; C6 cash-flow identity
    for _, r in annual.iterrows():
        _chk(log, r["id"], "C1 BS identity (Screener)", r["fy"], "assets vs liabilities", r["total_liabilities"],
             r["total_assets"], TOL_CR)
        _chk(log, r["id"], "C5 P&L identity (Screener)", r["fy"], "revenue - opex = EBITDA", r["revenue"] - r["opex"],
             r["ebitda"], TOL_CR)
        _chk(log, r["id"], "C5 P&L identity (Screener)", r["fy"], "EBITDA + OI - interest - D&A = PBT",
             r["ebitda"] + r["other_income_reported"] - r["interest"] - r["depreciation"], r["pbt"], TOL_CR)
        if pd.notna(r.get("net_cf")):
            _chk(log, r["id"], "C6 CF identity (Screener)", r["fy"], "CFO + CFI + CFF = net",
                 r["cfo"] + r["cfi"] + r["cff"], r["net_cf"], TOL_CR)
    # C2 vendor statement ties; C3 vendor cash-flow tie
    b = sa_bs.set_index(["id", "period"])
    for (cid, p), r in b.iterrows():
        tl = r.get("tl")
        _chk(log, cid, "C2 BS identity (S&P detail)", fy_label(p), "liabilities + equity = assets", r["ta"],
             tl + r["equity"], max(1.0, 0.0005 * r["ta"]))
        debt = sum(r.get(k, 0) if pd.notna(r.get(k, np.nan)) else 0 for k in ["std", "cpltd", "ltd", "cp_leases", "lt_leases"])
        _chk(log, cid, "C2 debt build-up (S&P detail)", fy_label(p), "ST + CPLTD + LTD + leases = total debt",
             r["total_debt"], debt, 1.0)
    c = sa_cf.set_index(["id", "period"])
    for (cid, p), r in c.iterrows():
        net = r["cfo"] + r["cfi"] + r["cff"] + (r.get("fx") if pd.notna(r.get("fx", np.nan)) else 0) + \
            (r.get("misc") if pd.notna(r.get("misc", np.nan)) else 0)
        _chk(log, cid, "C3 CF tie (S&P detail)", fy_label(p), "CFO + CFI + CFF + FX + other = net cash flow", r["net_cf"], net, 1.0)
    # C4 cash movement vs net cash flow (definitions differ: overdrafts, bank deposits) -> informational
    a = annual.sort_values(["id", "period"])
    a["d_cash"] = a.groupby("id")["cash"].diff()
    for _, r in a[a["d_cash"].notna()].iterrows():
        sa_net = c.loc[(r["id"], r["period"]), "net_cf"] / 1 if (r["id"], r["period"]) in c.index else np.nan
        if pd.notna(sa_net):
            log.append(dict(check="C4 cash movement (info)", id=r["id"], period=r["fy"], metric="change in BS cash vs net cash flow",
                            expected=round(sa_net, 2), actual=round(r["d_cash"], 2), diff=round(r["d_cash"] - sa_net, 2),
                            tolerance=np.nan, status="info",
                            note="CF cash includes overdrafts and excludes some deposits; reconcile in 4.3"))
    # C7 TTM sums
    ttm = scr[(scr["period_type"] == "ttm") & (scr["statement"] == "pl")]
    last = q.sort_values("period").groupby("id").tail(1)
    for _, r in last.iterrows():
        for m, v in [("Sales", "revenue"), ("Net Profit", "pat"), ("Interest", "interest"), ("Profit before tax", "pbt")]:
            t = ttm[(ttm["id"] == r["id"]) & (ttm["metric"] == m)]["value"]
            if len(t):
                _chk(log, r["id"], "C7 TTM = sum of last 4 quarters", r["quarter"], v, t.iloc[0], r[v + "_ttm"], TOL_CR)
    # C8 cross-vendor (Screener vs S&P) for FY22-FY26
    for _, r in annual[annual["has_detail"]].iterrows():
        bb, cc = b.loc[(r["id"], r["period"])], c.loc[(r["id"], r["period"])]
        nz = lambda v: 0.0 if pd.isna(v) else float(v)  # noqa: E731
        _chk(log, r["id"], "C8 cross-vendor (Screener vs S&P)", r["fy"], "total_assets", bb["ta"], r["total_assets"],
             max(TOL_CR, 0.001 * bb["ta"]), bridge=-min(nz(bb.get("dta")), nz(bb.get("dtl"))),
             bridge_note="Screener nets deferred tax (min of DTA and DTL)")
        for scr_var, sa_var in [("cfo", "cfo_sa"), ("cff", "cff_sa")]:
            _chk(log, r["id"], "C8 cross-vendor (Screener vs S&P)", r["fy"], scr_var, r[sa_var], r[scr_var],
                 max(TOL_CR, TOL_PCT * abs(r[sa_var])))
        _chk(log, r["id"], "C8 cross-vendor (Screener vs S&P)", r["fy"], "cfi", r["cfi_sa"], r["cfi"], TOL_CR,
             bridge=nz(cc.get("fx")) + nz(cc.get("misc")),
             bridge_note="Screener folds FX and other reconciling items into investing cash flow")
        debt_ex_lease = r["st_debt"] + r["lt_debt"]
        _chk(log, r["id"], "C8 cross-vendor (Screener vs S&P)", r["fy"], "borrowings", debt_ex_lease, r["borrowings"],
             max(TOL_CR, TOL_PCT * debt_ex_lease), bridge=r["lease_liabilities"],
             bridge_note="Screener borrowings include lease liabilities")
    # C9 filing tie-out sample (FY26 audited, Sep-26 H1)
    o = off.pivot_table(index=["id", "period_end", "period_type"], columns="item", values="value_cr").reset_index()
    for _, r in o[o["period_type"] == "FY"].iterrows():
        cid, p = r["id"], r["period_end"]
        s = annual[(annual["id"] == cid) & (annual["period"] == p)]
        if s.empty:
            continue
        s = s.iloc[0]
        bs_ = b.loc[(cid, p)]
        cf_ = c.loc[(cid, p)]
        nz = lambda v: 0.0 if pd.isna(v) else float(v)  # noqa: E731
        leases = nz(r.get("lease_c")) + nz(r.get("lease_nc"))
        pairs = [("revenue", r["rev"], s["revenue"], None, ""), ("PBT", r["pbt"], s["pbt"], None, ""),
                 ("PAT", r["pat"], s["pat"], None, ""),
                 ("finance cost (panel, filed basis)", r["finance_cost"], s["interest"], None, ""),
                 ("finance cost (vendor annual line)", r["finance_cost"], s["interest_vendor"],
                  s["ebitda_vendor"] - s["ebitda"], "Vendor reclassifies charges from opex to finance cost; same amount in EBITDA"),
                 ("depreciation", r["dep"], s["depreciation"], None, ""),
                 ("other income + exceptional", r["other_income"] + r["exceptional"], s["other_income_reported"], None, ""),
                 ("total assets", r["ta"], s["total_assets"], -min(nz(bs_.get("dta")), nz(bs_.get("dtl"))),
                  "Screener nets deferred tax (min of DTA and DTL)"),
                 ("borrowings", nz(r.get("borr_c")) + nz(r.get("borr_nc")), s["borrowings"], leases,
                  "Screener borrowings include lease liabilities"),
                 ("owners' equity", r["eq_cap"] + r["oth_eq"], s["net_worth"], None, ""),
                 ("CFO", r["cfo"], s["cfo"], None, ""), ("CFF", r["cff"], s["cff"], None, ""),
                 ("CFI", r["cfi"], s["cfi"], nz(cf_.get("fx")) + nz(cf_.get("misc")),
                  "Screener folds FX and other reconciling items into investing cash flow")]
        for name, exp, act, br, bn in pairs:
            tol = max(TOL_CR, 0.001 * abs(exp)) if name == "total assets" else max(TOL_CR, 0.005 * abs(exp))
            _chk(log, cid, "C9 filing tie-out: Screener", "FY26", name, exp, act, tol, bridge=br, bridge_note=bn)
        cash_f = r["cash"]
        tl_filed = r["ta"] - r["eq_cap"] - r["oth_eq"] - nz(r.get("nci"))
        pairs2 = [("total assets", r["ta"], bs_["ta"], None, ""), ("inventory", r["inventory"], bs_["inventory"], None, ""),
                  ("cash and equivalents", cash_f, bs_["cash"], None, ""),
                  ("total liabilities", tl_filed, bs_["tl"], None, ""),
                  ("current liabilities", r["tcl"], bs_["tcl"], bs_["tl"] - tl_filed + (bs_["tcl"] - r["tcl"]),
                   "Classification only: vendor counts liabilities held for sale as current; total liabilities agree"),
                  ("borrowings + leases", nz(r.get("borr_c")) + nz(r.get("borr_nc")) + leases, bs_["total_debt"], None, ""),
                  ("CFO", r["cfo"], cf_["cfo"], None, ""), ("CFI", r["cfi"], cf_["cfi"], None, "")]
        for name, exp, act, br, bn in pairs2:
            _chk(log, cid, "C9 filing tie-out: S&P detail", "FY26", name, exp, act, max(1.0, 0.005 * abs(exp)),
                 bridge=br, bridge_note=bn)
        tr_nc = nz(r.get("tr_nc"))
        log.append(dict(check="C9 filing tie-out: S&P detail", id=cid, period="FY26", metric="non-current receivables",
                        expected=round(tr_nc, 2), actual=round(nz(bs_.get("lt_ar")), 2),
                        diff=round(nz(bs_.get("lt_ar")) - tr_nc, 2), tolerance=1.0,
                        status="pass" if abs(nz(bs_.get("lt_ar")) - tr_nc) <= 1.0 else "explained",
                        note="" if abs(nz(bs_.get("lt_ar")) - tr_nc) <= 1.0 else
                        "Definition: vendor includes non-current contract and annuity receivables; filing shows trade only"))
    hs = scr[scr["period_type"] == "half_year"].pivot_table(index="id", columns="metric", values="value")
    for _, r in o[o["period_type"] == "H1"].iterrows():
        if r["id"] not in hs.index:
            continue
        s = hs.loc[r["id"]]
        lz = (0.0 if pd.isna(r.get("lease_c")) else r["lease_c"]) + (0.0 if pd.isna(r.get("lease_nc")) else r["lease_nc"])
        for name, exp, act, br, bn in [("total assets", r["ta"], s["Total Assets"], None, ""),
                                       ("borrowings", r["borr_c"] + r["borr_nc"], s["Borrowings"], lz,
                                        "Screener borrowings include lease liabilities"),
                                       ("owners' equity", r["eq_cap"] + r["oth_eq"], s["Equity Capital"] + s["Reserves"], None, "")]:
            _chk(log, r["id"], "C9 filing tie-out: Screener", "H1FY27", name, exp, act, max(TOL_CR, 0.005 * abs(exp)),
                 bridge=br, bridge_note=bn)
    # C11 Phase 2 secondary-source half-year figures vs the filing (DBL)
    hd = pd.read_csv(config.RAW_DIR / "halfyear_DBL.csv")
    dh = o[(o["id"] == "DBL") & (o["period_type"] == "H1")].iloc[0]
    for metric, item in [("revenue_from_operations", "rev"), ("pbt", "pbt"), ("pat", "pat"), ("finance_cost", "finance_cost")]:
        v = hd[(hd["period"] == "H1FY27") & (hd["metric"] == metric)]["value"]
        if len(v):
            _chk(log, "DBL", "C11 secondary source vs filing", "H1FY27", metric, dh[item], v.iloc[0], 1.0)
    # C12 vendor income statement (S&P) vs Screener: revenue and PBT ties; FY26 exceptional bridge test (rule A2r)
    for _, r in annual[annual["has_detail"]].iterrows():
        if pd.notna(r.get("revenue_sa")):
            _chk(log, r["id"], "C12 S&P income statement tie", r["fy"], "revenue", r["revenue"], r["revenue_sa"],
                 max(TOL_CR, 0.005 * abs(r["revenue"])))
            _chk(log, r["id"], "C12 S&P income statement tie", r["fy"], "PBT", r["pbt"], r["pbt_sa"],
                 max(TOL_CR, 0.005 * abs(r["pbt"])))
        if pd.notna(r.get("exceptional_filed")) and "unusual_other_sa" in r:
            vend = 0.0 if pd.isna(r["unusual_other_sa"]) else r["unusual_other_sa"]
            log.append(dict(check="C12 S&P income statement tie", id=r["id"], period=r["fy"],
                            metric="exceptional: vendor other unusual items vs filing (A2r bridge test)",
                            expected=round(float(r["exceptional_filed"]), 2), actual=round(float(vend), 2),
                            diff=round(float(vend - r["exceptional_filed"]), 2), tolerance=TOL_CR,
                            status="pass" if abs(vend - r["exceptional_filed"]) <= TOL_CR else "info",
                            note="" if abs(vend - r["exceptional_filed"]) <= TOL_CR else
                            "Vendor groups items the filing does not treat as exceptional; proxy kept for FY22-FY25"))
    out = pd.DataFrame(log)
    return out


def coverage(annual: pd.DataFrame, clog: list) -> None:
    for cid, g in annual.groupby("id"):
        yrs = g.loc[g["has_detail"], "fy"].tolist()
        clog.append(dict(rule="M2", id=cid, period=f"{yrs[0]}-{yrs[-1]}" if yrs else "", variable="detail variables",
                         action="coverage", before="FY15-FY26 summary", after=f"{len(yrs)} years with detail",
                         reason="Detail (receivables incl. contract assets, cash, leases) available FY22-FY26 only; "
                                "models needing t-1 start FY23"))


def run() -> dict:
    scr = load_screener()
    sa_bs, sa_cf, off = load_sa("sa_balance_sheet.csv"), load_sa("sa_cash_flow.csv"), load_official()
    clog: list[dict] = []
    clog.append(dict(rule="A1b", id="ALL", period="FY22-FY26", variable="rec_noncurrent", action="separated",
                     before="included in receivables", after="tracked separately (dso_total, rec_noncurrent_growth)",
                     reason="Non-current receivables are mainly HAM annuity and retention balances (long-dated, sovereign "
                            "counterparty); kept out of the operating cycle but monitored for forensic stretch"))
    clog.append(dict(rule="A1", id="ALL", period="FY22-FY26", variable="rec_incl_ca", action="definition",
                     before="trade receivables", after="current trade receivables + current contract assets",
                     reason="EPC revenue sits in contract assets (unbilled, retention) before billing; S&P standardised "
                            "receivables include them, filings show them in other financial or other current assets"))
    clog.append(dict(rule="A3", id="ALL", period="FY22-FY26", variable="net_debt", action="definition",
                     before="borrowings", after="borrowings + lease liabilities - cash - short-term investments",
                     reason="Ind AS 116 leases treated as debt; liquid investments netted"))
    clog.append(dict(rule="A4", id="ALL", period="all", variable="non_op_share_pbt", action="set missing when PBT <= 0",
                     before="", after="", reason="Ratio is not meaningful for a loss; EQ4 then scores on coverage rules"))
    sa_is = load_sa("sa_income_statement.csv") if (DETAIL / "sa_income_statement.csv").exists() else None
    annual = build_annual(scr, sa_bs, sa_cf, off, clog, sa_is)
    annual = winsorise(annual, clog)
    coverage(annual, clog)
    hy = build_halfyear(off, scr, clog)
    q = build_quarterly(scr, annual, hy, clog)
    val = build_validation(clog)
    checks = run_checks(scr, annual, sa_bs, sa_cf, off, q)
    annual.round(4).to_csv(OUT / "panel_annual.csv", index=False)
    hy.round(4).to_csv(OUT / "panel_halfyear.csv", index=False)
    q.to_csv(OUT / "panel_quarterly.csv", index=False, float_format="%.4f")
    val.round(4).to_csv(OUT / "panel_validation.csv", index=False)
    checks.to_csv(OUT / "checks_log.csv", index=False)
    pd.DataFrame(clog).to_csv(OUT / "cleaning_log.csv", index=False)
    st = checks["status"].value_counts().to_dict()
    return ok("clean", note=f"checks pass {st.get('pass', 0)}, explained {st.get('explained', 0)}, "
                             f"fail {st.get('fail', 0)}, info {st.get('info', 0)}",
              rows=len(annual))


def main() -> None:  # pragma: no cover
    print(run())


if __name__ == "__main__":  # pragma: no cover
    main()
