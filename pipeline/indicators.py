"""Indicator assembly for the CDPS engine (Tracker step 5.4).

Builds the 28-indicator input that pipeline/score_stage.py scores:

* latest snapshot  data/processed/indicators_latest.csv   one row per company x indicator
* annual history   data/processed/indicators_annual.csv   FY22-FY26, detail basis, for the trend
                   chart and the trajectory fallback (no look-ahead: only data known at FY end)

Frequency rules (config/anchors.yaml `freq`):
  Q  EQ4, LS1, LS2 use the latest TTM quarter (panel_quarterly / analysis_quarterly)
  A/H  annual FY26 values from Phase 4 (half-yearly balances replace them when two comparable
       half-year filings exist; until then the annual value stands)
  D  MK1, MK2 from data/raw/prices.csv when the daily job has written it, otherwise from the
     dated register data/raw/market_returns.csv
  E/W  MK4 and MK5 from the rating and event registers by the rubric in anchors.yaml
Rule-based indicators FR7, MK4 and MK5 are scored with the rubric; their *value* is the rubric score.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from . import config

RATING_SCALE = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-",
                "B+", "B", "B-", "C", "D"]
SUB_IG = set(RATING_SCALE[RATING_SCALE.index("BB+"):])


def _p(name: str) -> pd.DataFrame:
    return pd.read_csv(config.PROCESSED_DIR / f"{name}.csv")


def rating_grade(text: str) -> str | None:
    t = str(text).upper().replace("CARE ", "").replace("CRISIL ", "").replace("IND ", "").replace("[ICRA]", "")
    for g in sorted(RATING_SCALE, key=len, reverse=True):
        if t.strip().startswith(g):
            return g
    return None


def mk4_action_score(row: pd.Series) -> int | None:
    """Rubric MK4: 0 upgrade/positive, 20 stable/reaffirmed, 60 negative outlook or watch,
    80 downgrade, 100 sub-investment grade or default. Status-only disclosures are ignored."""
    action = str(row["action"]).lower()
    outlook = str(row.get("outlook_watch", "")).lower()
    if "status" in action:
        return None
    grade = rating_grade(row["rating"])
    if grade in SUB_IG or grade == "D":
        return 100
    if "downgrad" in action:
        return 80
    if "negative" in outlook or "watch negative" in outlook:
        return 60
    if "upgrad" in action or "positive" in outlook:
        return 0
    return 20


def mk4(as_of: str, window_days: int = 365) -> pd.Series:
    """Latest action per agency within the window, then the most severe across agencies."""
    r = pd.read_csv(config.DATA_DIR / "raw" / "ratings_history.csv", parse_dates=["date"])
    t = pd.Timestamp(as_of)
    r = r[(r["date"] <= t) & (r["date"] > t - pd.Timedelta(days=window_days))].copy()
    r["score"] = r.apply(mk4_action_score, axis=1)
    r = r.dropna(subset=["score"])
    r["agency_key"] = r["agency"].str.split().str[0]
    latest = r.sort_values("date").groupby(["id", "agency_key"]).tail(1)
    return latest.groupby("id")["score"].max()


def mk5(as_of: str, window_days: int = 730) -> pd.Series:
    """Rubric MK5: 100 material (a KO4-class regulatory event in the window), 30 minor (a KO4-review
    event, or an Emphasis of Matter on an investigation/court matter, or a governance red flag in the
    text classifier), 0 none."""
    ev = pd.read_csv(config.DATA_DIR / "events.csv", parse_dates=["date"])
    t = pd.Timestamp(as_of)
    ev = ev[(ev["date"] <= t) & (ev["date"] > t - pd.Timedelta(days=window_days))]
    out = {cid: 0 for cid in config.company_ids()}
    for cid, g in ev.groupby("id"):
        if (g["ko_candidate"] == "KO4").any():
            out[cid] = 100
        elif (g["ko_candidate"] == "KO4-review").any():
            out[cid] = max(out.get(cid, 0), 30)
    dfl = config.PROCESSED_DIR / "disclosure_flags.csv"
    if dfl.exists():
        d = pd.read_csv(dfl)
        for _, r in d.iterrows():
            if r["emphasis_of_matter"] and any(k in str(r["emphasis_of_matter"]).lower()
                                               for k in ("cbi", "investigat", "chargesheet", "court")):
                out[r["id"]] = max(out.get(r["id"], 0), 30)
    tf = config.PROCESSED_DIR / "textflags_company.csv"
    if tf.exists():
        c = pd.read_csv(tf)
        for _, r in c.iterrows():
            if r["id"] in out and r["governance_red_flags"] > 0:
                out[r["id"]] = max(out[r["id"]], 30)
    return pd.Series(out)


def market_from_prices(as_of: str) -> pd.DataFrame | None:
    path = config.RAW_DIR / "prices.csv"
    if not path.exists():
        return None
    px = pd.read_csv(path, parse_dates=["date"])
    t = pd.Timestamp(as_of)
    px = px[px["date"] <= t]
    rows = []
    bench = px[px["id"] == "NIFTY_INFRA"].set_index("date")["close"]
    for cid in config.company_ids():
        s = px[px["id"] == cid].set_index("date")["close"].sort_index()
        s = s[s.index > s.index.max() - pd.Timedelta(days=365)]
        b = bench[bench.index >= s.index.min()]
        if len(s) < 200 or len(b) < 200:
            return None
        ret = s.iloc[-1] / s.iloc[0] - 1
        bret = b.iloc[-1] / b.iloc[0] - 1
        mdd = (s / s.cummax() - 1).min()
        rows.append({"id": cid, "MK1": ret - bret, "MK2": mdd, "as_of": s.index.max().date().isoformat(),
                     "source": "prices.csv (daily closes)"})
    return pd.DataFrame(rows)


def market_from_register() -> pd.DataFrame:
    m = pd.read_csv(config.RAW_DIR / "market_returns.csv")
    return pd.DataFrame({"id": m["id"], "MK1": m["excess_return_12m"], "MK2": m["drawdown_from_52w_high"],
                         "as_of": m["as_of"],
                         "source": "market_returns.csv (1-yr return vs index; drawdown from 52-week high)"})


def pledge_latest(as_of: str) -> pd.Series:
    p = pd.read_csv(config.RAW_DIR / "pledge.csv", parse_dates=["quarter_end"])
    p = p[p["quarter_end"] <= pd.Timestamp(as_of)]
    last = p.sort_values("quarter_end").groupby("id").tail(1).set_index("id")
    return last["pledged_pct_of_promoter"] / 100.0


def latest_snapshot(as_of: str | None = None) -> pd.DataFrame:
    as_of = as_of or date.today().isoformat()
    base = _p("indicators_phase4")[["id", "code", "fy", "value", "source"]].copy()
    base["period"] = base["fy"]
    base = base.drop(columns="fy")

    # FR4 (calibration decision C1, step 5.5): score the excess of MAD over its expected value at n
    bf = _p("benford_summary")
    pooled = bf[bf["scope"].str.startswith("pooled FY")].set_index("id")
    m = base["code"] == "FR4"
    base.loc[m, "value"] = base.loc[m, "id"].map(pooled["mad_excess"])
    base.loc[m, "source"] = "benford_summary.mad_excess (pooled FY22-FY26)"

    # Q indicators: latest TTM quarter
    aq = _p("analysis_quarterly")
    pq = _p("panel_quarterly")
    q = aq.merge(pq[["id", "period", "net_debt", "ebitda_ttm", "pbt_ttm", "bs_date"]], on=["id", "period"])
    q = q[q["ebitda_margin_ttm"].notna()].copy()
    q["EQ4"] = q["other_income_share_pbt_ttm"].where(q["pbt_ttm"] > 0)
    q["LS1"] = q["net_debt"] / q["ebitda_ttm"]
    q["LS2"] = q["icr_ebit_ttm"]
    srcs = {"EQ4": "analysis_quarterly.other_income_share_pbt_ttm", "LS1": "panel_quarterly.net_debt / ebitda_ttm",
            "LS2": "analysis_quarterly.icr_ebit_ttm"}
    for code, src in srcs.items():
        # latest quarter with a value (a company whose half-year balance sheet is not yet filed keeps the prior one)
        last = q[q[code].notna()].sort_values("period").groupby("id").tail(1).set_index("id")
        mm = base["code"] == code
        base.loc[mm, "value"] = base.loc[mm, "id"].map(last[code])
        base.loc[mm, "period"] = base.loc[mm, "id"].map(last["quarter"]) + " TTM"
        base.loc[mm, "source"] = src

    extra = []
    an = config.PROCESSED_DIR / "anomaly_latest.csv"
    if an.exists():
        a = pd.read_csv(an)
        for _, r in a.iterrows():
            extra.append({"id": r["id"], "code": "FR8", "value": r["FR8_value"], "period": r["period"],
                          "source": "anomaly_latest.FR8_value (risk-oriented Isolation Forest percentile)"})
    mk = market_from_prices(as_of)
    if mk is None:
        mk = market_from_register()
    for _, r in mk.iterrows():
        extra.append({"id": r["id"], "code": "MK1", "value": r["MK1"], "period": r["as_of"], "source": r["source"]})
        extra.append({"id": r["id"], "code": "MK2", "value": r["MK2"], "period": r["as_of"], "source": r["source"]})
    pl = pledge_latest(as_of)
    k4, k5 = mk4(as_of), mk5(as_of)
    for cid in config.company_ids():
        extra.append({"id": cid, "code": "MK3", "value": pl.get(cid, np.nan), "period": as_of,
                      "source": "pledge.csv (latest quarter)"})
        extra.append({"id": cid, "code": "MK4", "value": k4.get(cid, 20), "period": as_of,
                      "source": "ratings_history.csv, rubric MK4 (latest action per agency, 12 months)"})
        extra.append({"id": cid, "code": "MK5", "value": k5.get(cid, 0), "period": as_of,
                      "source": "events.csv + disclosure_flags + textflags, rubric MK5 (24 months)"})
    out = pd.concat([base, pd.DataFrame(extra)], ignore_index=True)
    out["as_of"] = as_of
    order = list(config.indicator_specs())
    out["_o"] = out["code"].map({c: i for i, c in enumerate(order)})
    return out.sort_values(["id", "_o"]).drop(columns="_o").reset_index(drop=True)


def annual_history() -> pd.DataFrame:
    """Detail-basis indicators per fiscal year (FY22-FY26), using only data known at each FY end."""
    a = _p("analysis_annual")
    m = _p("models_annual")
    p = _p("panel_annual")[["id", "fy", "period", "rec_stretch_pp"]]
    df = a.merge(m, on=["id", "fy", "period", "has_detail"]).merge(p, on=["id", "fy", "period"])
    df = df[df["has_detail"] == True]  # noqa: E712
    cols = {"EQ1": "cfo_pat_3y", "EQ2": "sloan_accruals", "EQ3": "benD_M", "EQ4": "non_op_share_pbt",
            "CF1": "cfo_ebitda_3y", "CF2": "fcf_margin", "CF3": "ccc_incl_ca", "CF4": "delta_nwc_days",
            "CF5": "cfo_cov_5y", "LS1": "nd_ebitda", "LS2": "icr_ebit", "LS3": "cash_dscr", "LS4": "altD_Z",
            "LS5": "ohlD_P", "LS6": "pioD_F", "FR2": "mon_C", "FR3": "dec_F"}
    rows = []
    an = config.PROCESSED_DIR / "anomalies.csv"
    anom = pd.read_csv(an) if an.exists() else pd.DataFrame(columns=["id", "period", "if_percentile"])
    for _, r in df.iterrows():
        for code, col in cols.items():
            rows.append({"id": r["id"], "fy": r["fy"], "code": code, "value": r[col]})
        rows.append({"id": r["id"], "fy": r["fy"], "code": "FR1", "value": r["rec_stretch_pp"] / 100.0})
        fr8 = anom[(anom["id"] == r["id"]) & (anom["period"] == r["period"])]["if_percentile"]
        rows.append({"id": r["id"], "fy": r["fy"], "code": "FR8", "value": fr8.iloc[0] if len(fr8) else np.nan})
        fy_end = r["period"]
        rows.append({"id": r["id"], "fy": r["fy"], "code": "MK3", "value": pledge_latest(fy_end).get(r["id"], np.nan)})
        rows.append({"id": r["id"], "fy": r["fy"], "code": "MK4", "value": mk4(fy_end).get(r["id"], np.nan)})
    h = pd.DataFrame(rows)
    # FR5-FR7 exist for FY26 only (disclosure register); add them to the FY26 rows
    ph4 = _p("indicators_phase4")
    fy26 = ph4[ph4["code"].isin(["FR5", "FR6", "FR7"])][["id", "code", "value"]].assign(fy="FY26")
    return pd.concat([h, fy26], ignore_index=True)


def run() -> dict:
    snap = latest_snapshot()
    snap.to_csv(config.PROCESSED_DIR / "indicators_latest.csv", index=False)
    hist = annual_history()
    hist.to_csv(config.PROCESSED_DIR / "indicators_annual.csv", index=False)
    return {"stage": "indicators", "status": "ok", "rows": len(snap), "history_rows": len(hist)}


if __name__ == "__main__":  # pragma: no cover
    print(run())
