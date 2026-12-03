"""Forensic and distress models (Tracker steps 4.5-4.7; formulas in Guideline Annex A).

Two bases are computed side by side:
  D (detail)  S&P Global standardised statements FY22-FY26 (+ filings): every model variable as published in the
              original paper; change variables start FY23 (Dechow FY24, it needs two lags of receivables).
  S (summary) Screener summary statements FY15-FY26, the only basis available for the long history and for the
              back-test firms (step 5.6). Variables the summary cannot supply are set out explicitly below.

Models
  Beneish M-score (8 variables, Beneish 1999)          EQ3   M > -1.78 likely manipulator; -2.22 watch line
  Altman Z'' (non-manufacturing / EM, Altman 2005)     LS4   > 2.60 safe; 1.10-2.60 grey; < 1.10 distress
  Ohlson O-score (Ohlson 1980), India-adapted SIZE     LS5   probability = 1 / (1 + e^-O)
  Piotroski F-score (Piotroski 2000)                   LS6   7-9 strong; 0-3 weak
  Dechow F-score, Model 1 (Dechow et al. 2011)         FR3   F > 1 above normal; > 1.85 substantial; > 2.45 high
  Montier C-score (Montier 2008)                       FR2   0-6; >= 4 strong warning
  Benford first-digit test (Nigrini 2012)              FR4   MAD <= 0.006 close ... > 0.015 nonconformity

Adaptation rules (logged in cleaning_log via run()):
  A8  Gross margin = (revenue - cost of revenue - other operating expenses) / revenue ("contribution margin"):
      the vendor moves sub-contracting between the two cost lines (PNC FY25), so only their sum is stable.
  A9  Retained earnings = other equity - securities premium: Ind AS reports "other equity"; the vendor's retained
      earnings line is frozen for Ashoka FY24-FY26 (growth booked in AOCI). Same rule for every company.
  A10 Ohlson SIZE = ln(total assets in USD million at 1968-69 prices): Rs crore x 10 -> INR million, deflated with
      India's GDP deflator to 1968-69 and converted at the 1968 rate of Rs 7.50 per USD, to stay on Ohlson's scale.
  A11 Summary-basis proxies: receivables via Screener debtor days; gross margin via EBITDA margin; AQI and SGAI
      set to 1 (neutral); working capital = other assets - other liabilities; Piotroski on 8 signals (no
      current ratio), rescaled x 9/8 for comparison.

Signals are inputs to an investigation, never findings of misstatement or fraud.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from ._stage import ok

OUT = config.PROCESSED_DIR
DETAIL = config.RAW_DIR / "detail"

BENEISH = {"const": -4.84, "DSRI": 0.920, "GMI": 0.528, "AQI": 0.404, "SGI": 0.892, "DEPI": 0.115, "SGAI": -0.172,
           "TATA": 4.679, "LVGI": -0.327}
ALTMAN = {"X1": 6.56, "X2": 3.26, "X3": 6.72, "X4": 1.05}
OHLSON = {"const": -1.32, "SIZE": -0.407, "TLTA": 6.03, "WCTA": -1.43, "CLCA": 0.0757, "OENEG": -1.72, "NITA": -2.37,
          "FUTL": -1.83, "INTWO": 0.285, "CHIN": -0.521}
DECHOW = {"const": -7.893, "rsst": 0.790, "ch_rec": 2.518, "ch_inv": 1.191, "soft": 1.979, "ch_cs": 0.171,
          "ch_roa": -0.932, "issue": 1.029}
DECHOW_UNCOND = 0.0037
FX_1968, DEFL_BASE_FY = 7.50, "FY1969"
BENFORD_P = np.log10(1 + 1 / np.arange(1, 10))
CHI2_CRIT_5PCT_8DF = 15.507


def _div(a, b):
    a, b = pd.Series(a, dtype=float), pd.Series(b, dtype=float)
    return (a / b).where(b.abs() > 1e-9)


def _pos(s):
    return pd.Series(s, dtype=float).where(pd.Series(s, dtype=float) > 0)


def zone_altman(z):
    return np.where(pd.isna(z), "", np.where(z > 2.60, "safe", np.where(z >= 1.10, "grey", "distress")))


def zone_beneish(m):
    return np.where(pd.isna(m), "", np.where(m > -1.78, "likely manipulator", np.where(m > -2.22, "watch", "unlikely")))


def zone_dechow(f):
    return np.where(pd.isna(f), "", np.where(f > 2.45, "high", np.where(f > 1.85, "substantial",
                                                                         np.where(f > 1.0, "above normal", "normal"))))


# ------------------------------------------------------------------------------------------------ inputs
def load_inputs() -> pd.DataFrame:
    """Panel (Phase 3) plus the extra vendor items the models need, Rs crore."""
    p = pd.read_csv(OUT / "panel_annual.csv").sort_values(["id", "period"]).reset_index(drop=True)
    extra = []
    for f, items in [("sa_balance_sheet.csv", ["ta", "lt_inv", "lt_leases", "cp_leases", "apic", "cash", "sti", "trading_sec"]),
                     ("sa_cash_flow.csv", ["equity_issued", "net_debt_issued"])]:
        d = pd.read_csv(DETAIL / f)
        d = d[d["item"].isin(items)].pivot_table(index=["id", "period"], columns="item", values="value_inr_mn") / 10.0
        extra.append(d)
    x = pd.concat(extra, axis=1).reset_index()
    x = x.rename(columns={"ta": "ta_sa", "cash": "cash_sa", "sti": "sti_only", "trading_sec": "trading_sec_sa"})
    p = p.merge(x, on=["id", "period"], how="left").copy()
    defl = pd.read_csv(config.RAW_DIR / "macro_deflator.csv").set_index("fy")["gdp_deflator_2011_12_100"]
    p["gdp_deflator"] = p["fy"].map(defl)
    p.attrs["deflator_base"] = float(defl[DEFL_BASE_FY])
    return p


def detail_vars(p: pd.DataFrame) -> pd.DataFrame:
    """Model variables on the detail basis (NaN outside FY22-FY26)."""
    d = p[["id", "period", "fy"]].copy()
    det = p["has_detail"]
    z = lambda c: p[c].fillna(0).where(det)  # noqa: E731
    d["TA"] = p["ta_sa"]
    d["TL"] = p["total_liabilities_ext"]
    d["CA"], d["CL"] = p["current_assets"], p["current_liabilities"]
    d["PPE"] = p["ppe_net"]
    d["CASH"] = p["cash_sa"].fillna(0).where(det)
    d["STI"] = z("sti_only") + z("trading_sec_sa")
    d["REC"], d["INV"] = p["rec_incl_ca"], p["inventory"].fillna(0).where(det)
    d["LTINV"] = z("lt_inv")
    d["LTD"] = z("lt_debt") + z("lt_leases")
    d["STD"] = z("st_debt") + z("cp_leases")
    d["SALES"] = p["revenue"]
    d["COGSD"] = p["cogs_sa"] + p["other_opex_sa"].fillna(0)
    d["SGA"] = p["sga_sa"]
    d["DEP"] = p["depreciation"]
    d["NI"], d["CFO"] = p["pat"], p["cfo"]
    d["EBIT"] = p["ebit"]
    d["EQ"] = p["total_equity_incl_nci"]
    d["RE"] = (p["reserves"] - z("apic")).where(det)                      # A9
    d["EQ_ISSUED"] = z("equity_issued")
    d["DEBT_ISSUED"] = z("net_debt_issued")
    d["TA_SCR"] = p["total_assets"]
    d["DEFL"] = p["gdp_deflator"]
    for c in ["TA", "TL", "CA", "CL", "PPE", "REC", "SALES", "COGSD", "SGA", "DEP", "NI", "CFO", "EBIT", "EQ"]:
        d[c] = d[c].where(det)
    return d


def summary_vars(p: pd.DataFrame, ebitda_col: str = "ebitda", ta_col: str = "total_assets") -> pd.DataFrame:
    """Model variables on the summary basis (Screener) - same layout for the universe and the back-test firms."""
    s = p[["id", "period", "fy"]].copy()
    s["TA"] = p[ta_col]
    s["NW"] = p["net_worth"]
    s["TL"] = p[ta_col] - p["net_worth"]
    s["OA"], s["OL"] = p["other_assets"], p["other_liabilities"]
    s["BORR"] = p["borrowings"]
    s["SALES"], s["EBITDA"] = p["revenue"], p[ebitda_col]
    s["DEP"] = p["depreciation"]
    s["EBIT"] = p[ebitda_col] - p["depreciation"]
    s["FA"] = p["fixed_assets"]
    s["NI"], s["CFO"] = p["pat"], p["cfo"]
    s["DD"] = p["debtor_days_trade"]
    s["RES"] = p["reserves"]
    s["EQCAP"] = p["equity_capital"]
    s["DEFL"] = p["gdp_deflator"]
    return s


# ------------------------------------------------------------------------------------------------ models
def beneish(v: pd.DataFrame, basis: str) -> pd.DataFrame:
    g = v.groupby("id")
    L = lambda s: s.groupby(v["id"]).shift(1)  # noqa: E731
    o = pd.DataFrame(index=v.index)
    if basis == "D":
        rs = _div(v["REC"], v["SALES"])
        gm = _div(v["SALES"] - v["COGSD"], v["SALES"])                               # A8
        aq = 1 - _div(v["CA"] + v["PPE"] + v["LTINV"], v["TA"])
        dr = _div(v["DEP"], v["DEP"] + v["PPE"])
        sg = _div(v["SGA"], v["SALES"])
        lv = _div(v["CL"] + v["LTD"], v["TA"])
        o["DSRI"] = _div(rs, L(rs))
        o["AQI"] = _div(aq, L(aq))
        o["SGAI"] = _div(sg, L(sg))
        o["TATA"] = _div(v["NI"] - v["CFO"], v["TA"])
    else:
        gm = _div(v["EBITDA"], v["SALES"])                                           # A11
        dr = _div(v["DEP"], v["DEP"] + v["FA"])
        lv = _div(v["BORR"] + v["OL"], v["TA"])
        o["DSRI"] = _div(v["DD"], L(v["DD"]))
        o["AQI"] = 1.0
        o["SGAI"] = 1.0
        o["TATA"] = _div(v["NI"] - v["CFO"], v["TA"])
    gm_ok = (gm > 0) & (L(gm) > 0)
    o["GMI"] = _div(L(gm), gm).where(gm_ok)
    o["SGI"] = _div(v["SALES"], L(v["SALES"]))
    o["DEPI"] = _div(L(dr), dr)
    o["LVGI"] = _div(lv, L(lv))
    del g
    m = BENEISH["const"] + sum(BENEISH[k] * o[k] for k in ["DSRI", "GMI", "AQI", "SGI", "DEPI", "SGAI", "TATA", "LVGI"])
    o["M"] = m
    o["M_zone"] = zone_beneish(m)
    return o.add_prefix(f"ben{basis}_")


def altman(v: pd.DataFrame, basis: str) -> pd.DataFrame:
    o = pd.DataFrame(index=v.index)
    if basis == "D":
        o["X1"] = _div(v["CA"] - v["CL"], v["TA"])
        o["X2"] = _div(v["RE"], v["TA"])
        o["X3"] = _div(v["EBIT"], v["TA"])
        o["X4"] = _div(v["EQ"], v["TL"])
    else:
        o["X1"] = _div(v["OA"] - v["OL"], v["TA"])
        o["X2"] = _div(v["RES"], v["TA"])
        o["X3"] = _div(v["EBIT"], v["TA"])
        o["X4"] = _div(v["NW"], v["BORR"] + v["OL"])
    o["Z"] = sum(ALTMAN[k] * o[k] for k in ALTMAN)
    o["Z_zone"] = zone_altman(o["Z"])
    return o.add_prefix(f"alt{basis}_")


def ohlson(v: pd.DataFrame, basis: str, defl_base: float) -> pd.DataFrame:
    L = lambda s: s.groupby(v["id"]).shift(1)  # noqa: E731
    o = pd.DataFrame(index=v.index)
    real_usd = v["TA"] * 10.0 / (v["DEFL"] / defl_base) / FX_1968                     # A10
    o["SIZE"] = np.log(real_usd.where(real_usd > 0))
    o["TLTA"] = _div(v["TL"], v["TA"])
    if basis == "D":
        o["WCTA"] = _div(v["CA"] - v["CL"], v["TA"])
        o["CLCA"] = _div(v["CL"], v["CA"])
    else:
        o["WCTA"] = _div(v["OA"] - v["OL"], v["TA"])
        o["CLCA"] = _div(v["OL"], v["OA"])
    o["OENEG"] = (v["TL"] > v["TA"]).astype(float).where(v["TL"].notna() & v["TA"].notna())
    o["NITA"] = _div(v["NI"], v["TA"])
    o["FUTL"] = _div(v["NI"] + v["DEP"], v["TL"])
    ni1 = L(v["NI"])
    o["INTWO"] = ((v["NI"] < 0) & (ni1 < 0)).astype(float).where(v["NI"].notna() & ni1.notna())
    o["CHIN"] = _div(v["NI"] - ni1, v["NI"].abs() + ni1.abs())
    o["O"] = OHLSON["const"] + sum(OHLSON[k] * o[k] for k in OHLSON if k != "const")
    o["P"] = 1 / (1 + np.exp(-o["O"]))
    return o.add_prefix(f"ohl{basis}_")


def _gt(a, b) -> pd.Series:
    """1.0 if a > b, 0.0 if not, NaN when either side is missing (no silent zeros)."""
    a, b = pd.Series(a, dtype=float), pd.Series(b, dtype=float)
    return (a > b).astype(float).where(a.notna() & b.notna())


def piotroski(v: pd.DataFrame, basis: str, ta_beg: pd.Series) -> pd.DataFrame:
    """ROA and asset turnover on beginning-of-year Screener total assets (both bases)."""
    L = lambda s: s.groupby(v["id"]).shift(1)  # noqa: E731
    o = pd.DataFrame(index=v.index)
    roa = _div(v["NI"], ta_beg)
    ato = _div(v["SALES"], ta_beg)
    zero = pd.Series(0.0, index=v.index)
    if basis == "D":
        lev = _div(v["LTD"], v["TA"])
        cr = _div(v["CA"], v["CL"])
        gm = _div(v["SALES"] - v["COGSD"], v["SALES"])
        no_issue = 1 - _gt(v["EQ_ISSUED"], zero)                         # 1 when no equity issued
        have = v["TA"].notna() & L(v["TA"]).notna()
    else:
        lev = _div(v["BORR"], v["TA"])
        cr = None
        gm = _div(v["EBITDA"], v["SALES"])
        no_issue = 1 - _gt(v["EQCAP"], L(v["EQCAP"]) + 0.5)
        have = v["TA"].notna() & L(v["TA"]).notna() & ta_beg.notna()
    sig = {
        "F1_roa_pos": _gt(roa, zero), "F2_cfo_pos": _gt(v["CFO"], zero), "F3_droa_pos": _gt(roa, L(roa)),
        "F4_accrual": _gt(_div(v["CFO"], ta_beg), roa), "F5_dlev_neg": _gt(L(lev), lev), "F7_no_equity": no_issue,
        "F8_dgm_pos": _gt(gm, L(gm)), "F9_dato_pos": _gt(ato, L(ato)),
    }
    if cr is not None:
        sig["F6_dcr_pos"] = _gt(cr, L(cr))
    for k, s in sig.items():
        o[k] = s.where(have)
    cols = sorted(sig)
    o["F"] = o[cols].sum(axis=1, min_count=len(cols))
    if basis == "S":
        o["F9eq"] = o["F"] * 9 / 8
    return o.add_prefix(f"pio{basis}_")


def dechow(v: pd.DataFrame, ta_scr: pd.Series) -> pd.DataFrame:
    L = lambda s: s.groupby(v["id"]).shift(1)  # noqa: E731
    o = pd.DataFrame(index=v.index)
    wc = (v["CA"] - v["CASH"] - v["STI"]) - (v["CL"] - v["STD"])
    nco = (v["TA"] - v["CA"] - v["LTINV"]) - (v["TL"] - v["CL"] - v["LTD"])
    fin = (v["STI"] + v["LTINV"]) - (v["LTD"] + v["STD"])
    avg_ta = (v["TA"] + L(v["TA"])) / 2
    o["rsst"] = _div((wc - L(wc)) + (nco - L(nco)) + (fin - L(fin)), avg_ta)
    o["ch_rec"] = _div(v["REC"] - L(v["REC"]), avg_ta)
    o["ch_inv"] = _div(v["INV"] - L(v["INV"]), avg_ta)
    o["soft"] = _div(v["TA"] - v["PPE"] - v["CASH"], v["TA"])
    cs = v["SALES"] - (v["REC"] - L(v["REC"]))
    o["ch_cs"] = _div(cs - L(cs), L(cs))
    avg_scr = (ta_scr + L(ta_scr)) / 2
    roa = _div(v["NI"], avg_scr)
    o["ch_roa"] = (roa - L(roa)).where(v["TA"].notna())
    o["issue"] = ((v["EQ_ISSUED"] > 0) | (v["DEBT_ISSUED"] > 0)).astype(float).where(v["TA"].notna())
    o["pv"] = DECHOW["const"] + sum(DECHOW[k] * o[k] for k in DECHOW if k != "const")
    o["prob"] = 1 / (1 + np.exp(-o["pv"]))
    o["F"] = o["prob"] / DECHOW_UNCOND
    o["F_zone"] = zone_dechow(o["F"])
    return o.add_prefix("dec_")


def montier(v: pd.DataFrame) -> pd.DataFrame:
    L = lambda s: s.groupby(v["id"]).shift(1)  # noqa: E731
    o = pd.DataFrame(index=v.index)
    gap = v["NI"] - v["CFO"]
    dso = _div(v["REC"], v["SALES"]) * 365
    dsi = _div(v["INV"], v["SALES"]) * 365
    oca = _div(v["CA"] - v["CASH"] - v["STI"] - v["REC"] - v["INV"], v["SALES"])
    dep = _div(v["DEP"], v["PPE"])
    have = v["TA"].notna() & L(v["TA"]).notna()
    sig = {"C1_gap_ni_cfo_up": gap > L(gap), "C2_dso_up": dso > L(dso), "C3_dsi_up": dsi > L(dsi),
           "C4_oca_rev_up": oca > L(oca), "C5_dep_ppe_down": dep < L(dep),
           "C6_ta_growth_gt10": _div(v["TA"], L(v["TA"])) - 1 > 0.10}
    for k, s in sig.items():
        o[k] = s.astype(float).where(have)
    o["C"] = o[list(sig)].sum(axis=1, min_count=6)
    return o.add_prefix("mon_")


# ------------------------------------------------------------------------------------------------ Benford
def first_digit(x: pd.Series) -> pd.Series:
    x = pd.to_numeric(x, errors="coerce").abs()
    x = x[(x >= 10)]                                      # Nigrini: drop numbers below 10 (low-digit noise)
    s = x.map(lambda v: f"{v:.6e}"[0])
    return s.astype(int)


def benford_values() -> pd.DataFrame:
    """Every line item of the S&P detail statements (INR million), FY22-FY26, exact duplicates within a
    company-year removed (a total repeated on two statements is one observation)."""
    frames = []
    for f in ["sa_balance_sheet.csv", "sa_cash_flow.csv", "sa_income_statement.csv"]:
        d = pd.read_csv(DETAIL / f)
        frames.append(pd.DataFrame({"id": d["id"], "fy": "FY" + d["period"].str[2:4], "source": f.split(".")[0],
                                    "item": d["item"], "value": d["value_inr_mn"]}))
    v = pd.concat(frames, ignore_index=True)
    return v.drop_duplicates(["id", "fy", "value"]).reset_index(drop=True)


def mad_expected(n: int) -> float:
    """Expected MAD when the data follow Benford exactly, sample size n (normal approximation:
    E|p_hat - p| = sqrt(2 p (1 - p) / (pi n))). At n = 400 it is about 0.012, so the fixed Nigrini cut-offs
    (calibrated on large transaction files) overstate nonconformity for a few hundred statement lines."""
    return float(np.mean(np.sqrt(2 * BENFORD_P * (1 - BENFORD_P) / (np.pi * n)))) if n else np.nan


def mad_pvalue(n: int, mad: float, sims: int = 5000, seed: int = 42) -> float:
    """Share of simulated Benford samples of size n whose MAD is at least the observed MAD."""
    if not n or pd.isna(mad):
        return np.nan
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(n, BENFORD_P / BENFORD_P.sum(), size=sims) / n
    return float(np.mean(np.abs(draws - BENFORD_P).mean(axis=1) >= mad - 1e-12))


def benford_test(digits: pd.Series) -> dict:
    n = int(len(digits))
    counts = np.array([(digits == d).sum() for d in range(1, 10)], dtype=float)
    act = counts / n if n else np.full(9, np.nan)
    mad = float(np.mean(np.abs(act - BENFORD_P))) if n else np.nan
    chi2 = float(np.sum((counts - n * BENFORD_P) ** 2 / (n * BENFORD_P))) if n else np.nan
    conf = ("" if not n else "close" if mad <= 0.006 else "acceptable" if mad <= 0.012
            else "marginal" if mad <= 0.015 else "nonconformity")
    e = mad_expected(n)
    return dict(n=n, mad=mad, chi2=chi2, chi2_reject_5pct=bool(chi2 > CHI2_CRIT_5PCT_8DF) if n else False,
                conformity_nigrini=conf, mad_expected=e, mad_excess=mad - e, p_sim=mad_pvalue(n, mad),
                low_power=n < 300, **{f"p{d}": act[d - 1] for d in range(1, 10)})


def benford(vals: pd.DataFrame) -> pd.DataFrame:
    fd = first_digit(vals["value"])
    vals = vals.loc[fd.index].assign(d=fd)
    rows = []
    for cid, g in vals.groupby("id"):
        rows.append(dict(id=cid, scope="pooled FY22-FY26", **benford_test(g["d"])))
        for fy, gy in g.groupby("fy"):
            rows.append(dict(id=cid, scope=fy, **benford_test(gy["d"])))
    rows.append(dict(id="UNIVERSE", scope="pooled all companies", **benford_test(vals["d"])))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------------------------------------ run
def compute_universe(p: pd.DataFrame) -> pd.DataFrame:
    base = p.attrs["deflator_base"]
    dv, sv = detail_vars(p), summary_vars(p)
    ta_beg = p.groupby("id")["total_assets"].shift(1)
    parts = [p[["id", "period", "fy", "has_detail"]],
             beneish(dv, "D"), beneish(sv, "S"), altman(dv, "D"), altman(sv, "S"),
             ohlson(dv, "D", base), ohlson(sv, "S", base),
             piotroski(dv, "D", ta_beg), piotroski(sv, "S", ta_beg),
             dechow(dv, p["total_assets"]), montier(dv)]
    return pd.concat(parts, axis=1)


def compute_validation(defl: pd.Series, base: float) -> pd.DataFrame:
    v = pd.read_csv(OUT / "panel_validation.csv").sort_values(["id", "period"]).reset_index(drop=True)
    v["gdp_deflator"] = v["fy"].map(defl)
    sv = summary_vars(v, ta_col="total_assets_implied")
    ta_beg = v.groupby("id")["total_assets_implied"].shift(1)
    return pd.concat([v[["id", "period", "fy", "basis"]], beneish(sv, "S"), altman(sv, "S"), ohlson(sv, "S", base),
                      piotroski(sv, "S", ta_beg)], axis=1)


def run() -> dict:
    p = load_inputs()
    m = compute_universe(p)
    defl = pd.read_csv(config.RAW_DIR / "macro_deflator.csv").set_index("fy")["gdp_deflator_2011_12_100"]
    val = compute_validation(defl, p.attrs["deflator_base"])
    bvals = benford_values()
    bf = benford(bvals)
    m.round(6).to_csv(OUT / "models_annual.csv", index=False)
    val.round(6).to_csv(OUT / "models_validation.csv", index=False)
    bf.round(6).to_csv(OUT / "benford_summary.csv", index=False)
    last = m[m["fy"] == m["fy"].max()].set_index("id")
    note = "; ".join(f"{c}: M {r['benD_M']:.2f}, Z'' {r['altD_Z']:.2f}, F {r['pioD_F']:.0f}" for c, r in last.iterrows())
    return ok("forensic", rows=len(m), note=note)


def main() -> None:  # pragma: no cover
    print(run())


if __name__ == "__main__":  # pragma: no cover
    main()
