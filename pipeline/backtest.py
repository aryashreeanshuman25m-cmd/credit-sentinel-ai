"""Back-test and lead time (Tracker step 5.6; build prompt P15).

Question: would the CDPS have warned before documented EPC stress events, using only data that
was public at the time, and how often does it warn for healthy controls?

Panel   summary (Screener) basis, FY15-FY26: the five universe companies plus the validation set
        (stress: Gayatri, Simplex, Sadbhav, HCC, Jaiprakash Associates; controls: KNR, H.G. Infra,
        NCC). Punj Lloyd is event-only (delisted, no data).
No look-ahead
        * FY t results count as public 60 days after the year end (SEBI LODR Reg. 33 deadline).
        * The anomaly indicator FR8 is fitted on firm-years <= t only (expanding window).
        * Peer percentiles use the same-year cross-section only.
Coverage
        Summary data support 13 of the 28 indicators (EQ1-EQ4, CF1-CF5, LS1, LS2, LS4-LS6, FR1, FR2
        partial, FR8). LS3, FR3-FR7 and the market pillar need detail, disclosure or price history
        that is not available for 2014-2022 defaulters; their pillars are re-weighted pro rata.
        Proxies (rule BT1-BT4) are listed in BT_RULES and in the Phase 5 document.
Outputs data/processed/backtest_indicators.csv, backtest_scores.csv, backtest_events.csv,
        backtest_metrics.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import anomaly, config, scoring

RESULTS_LAG_DAYS = 60
ALTMAN_S_BIAS = 1.66           # mean (summary Z'' - detail Z'') for the universe, FY22-FY26 (Phase 4)
FLAG = 56                      # Elevated or High
BT_RULES = {
    "BT1": "CF2 FCF margin proxied by (CFO + CFI) / revenue (no capex split in summary data)",
    "BT2": "LS4 Altman Z'' summary basis less the measured +1.66 bias versus detail basis",
    "BT3": "LS1 uses gross borrowings / EBITDA (cash not split out); CF3 uses Screener working-capital days",
    "BT4": "FR2 Montier C on five of six signals (no inventory days), rescaled to six",
}
CODES = ["EQ1", "EQ2", "EQ3", "EQ4", "CF1", "CF2", "CF3", "CF4", "CF5", "LS1", "LS2", "LS4", "LS5", "LS6",
         "FR1", "FR2", "FR8"]


def _div(a, b):
    with np.errstate(divide="ignore", invalid="ignore"):
        return (a / b).where(b.abs() > 1e-9)


def summary_panel() -> pd.DataFrame:
    keep = ["id", "fy", "period", "revenue", "ebitda", "other_income_reported", "interest", "depreciation",
            "pbt", "pat", "borrowings", "cfo", "cfi", "debtor_days_trade", "wc_days_screener", "fixed_assets",
            "other_assets", "net_worth", "total_assets"]
    u = pd.read_csv(config.PROCESSED_DIR / "panel_annual.csv")
    u = u[[c for c in keep if c in u.columns]].copy()
    v = pd.read_csv(config.PROCESSED_DIR / "panel_validation.csv").rename(columns={"total_assets_implied": "total_assets"})
    v = v[[c for c in keep if c in v.columns]].copy()
    mu = pd.read_csv(config.PROCESSED_DIR / "models_annual.csv")
    mv = pd.read_csv(config.PROCESSED_DIR / "models_validation.csv")
    mcols = ["id", "fy", "benS_M", "altS_Z", "ohlS_P", "pioS_F", "pioS_F9eq"]
    u = u.merge(mu[[c for c in mcols if c in mu.columns]], on=["id", "fy"], how="left")
    v = v.merge(mv[[c for c in mcols if c in mv.columns]], on=["id", "fy"], how="left")
    p = pd.concat([u.assign(group="universe"), v.assign(group="validation")], ignore_index=True)
    p["period"] = pd.to_datetime(p["period"])
    p["public_from"] = p["period"] + pd.Timedelta(days=RESULTS_LAG_DAYS)
    return p.sort_values(["id", "period"]).reset_index(drop=True)


def indicators(p: pd.DataFrame) -> pd.DataFrame:
    g = p.groupby("id")
    out = p[["id", "fy", "period", "public_from", "group"]].copy()
    r3 = lambda c: g[c].transform(lambda s: s.rolling(3, min_periods=3).sum())  # noqa: E731
    cum_pat, cum_cfo, cum_ebitda = r3("pat"), r3("cfo"), r3("ebitda")
    out["EQ1"] = _div(cum_cfo, cum_pat.where(cum_pat > 0))
    avg_ta = (p["total_assets"] + g["total_assets"].shift()) / 2
    out["EQ2"] = _div(p["pat"] - p["cfo"], avg_ta)
    out["EQ3"] = p["benS_M"]
    out["EQ4"] = _div(p["other_income_reported"], p["pbt"].where(p["pbt"] > 0))
    out["CF1"] = _div(cum_cfo, cum_ebitda.where(cum_ebitda > 0))
    out["CF2"] = _div(p["cfo"] + p["cfi"], p["revenue"])
    out["CF3"] = p["wc_days_screener"]
    out["CF4"] = g["wc_days_screener"].diff()
    out["CF5"] = g["cfo"].transform(lambda s: s.rolling(5, min_periods=5).std(ddof=1)
                                    / s.rolling(5, min_periods=5).mean().abs())
    out["LS1"] = _div(p["borrowings"], p["ebitda"].where(p["ebitda"] > 0))
    out.loc[(p["ebitda"] <= 0) & (p["borrowings"] > 0), "LS1"] = 99.0      # no EBITDA: worst bucket
    out["LS2"] = _div(p["pbt"] + p["interest"], p["interest"])
    out["LS4"] = p["altS_Z"] - ALTMAN_S_BIAS
    out["LS5"] = p["ohlS_P"]
    out["LS6"] = p["pioS_F9eq"] if "pioS_F9eq" in p else p["pioS_F"]
    rec = p["debtor_days_trade"] * p["revenue"] / 365
    out["FR1"] = rec.groupby(p["id"]).pct_change(fill_method=None) - g["revenue"].pct_change(fill_method=None)
    # FR2 Montier C, five signals (BT4)
    acc_gap = p["pat"] - p["cfo"]
    c1 = (acc_gap > acc_gap.groupby(p["id"]).shift()).astype(float)
    c2 = (p["debtor_days_trade"] > g["debtor_days_trade"].shift()).astype(float)
    oca = _div(p["other_assets"], p["revenue"])
    c4 = (oca > oca.groupby(p["id"]).shift()).astype(float)
    dep = _div(p["depreciation"], p["fixed_assets"])
    c5 = (dep < dep.groupby(p["id"]).shift()).astype(float)
    c6 = (p["total_assets"] > 1.10 * g["total_assets"].shift()).astype(float)
    first = g.cumcount() == 0
    sig = pd.concat([c1, c2, c4, c5, c6], axis=1)
    out["FR2"] = (sig.sum(axis=1) * 6 / 5).where(~first)
    # FR8: expanding-window Isolation Forest on summary features
    af = anomaly.annual_features(p.assign(total_assets_implied=p["total_assets"]))
    sc = anomaly.expanding_annual_scores(af)
    out = out.merge(sc[["id", "fy", "if_percentile"]].rename(columns={"if_percentile": "FR8"}),
                    on=["id", "fy"], how="left")
    return out


def score(ind: pd.DataFrame, pillar_weights: dict | None = None, specs: dict | None = None,
          floor_rule: dict | None | str = "config") -> pd.DataFrame:
    """CDPS per firm-year with same-year peer percentiles (no knock-outs: none observable in summary data)."""
    rows = []
    for fy, g in ind.groupby("fy"):
        for _, r in g.iterrows():
            sc = {}
            for c in CODES:
                peers = g.loc[g["id"] != r["id"], c].dropna().tolist()
                v = r[c]
                sc[c] = scoring.indicator_score(c, None if pd.isna(v) else float(v), peers, specs)
            res = scoring.compute_cdps(sc, [], pillar_weights, floor_rule)
            rows.append({"id": r["id"], "fy": fy, "period": r["period"], "public_from": r["public_from"],
                         "group": r["group"], "cdps": res.final, "base": res.base, "add_on": res.add_on,
                         "floor": res.floor, "band": res.band,
                         **{f"pillar_{p}": (round(x.score, 2) if x.score is not None else None)
                            for p, x in res.pillars.items()},
                         "indicators_scored": sum(v is not None for v in sc.values())})
    return pd.DataFrame(rows).sort_values(["id", "period"]).reset_index(drop=True)


def auc(pos: list[float], neg: list[float]) -> float:
    """Mann-Whitney AUC: probability a positive outranks a negative (ties count half)."""
    pos, neg = [x for x in pos if pd.notna(x)], [x for x in neg if pd.notna(x)]
    if not pos or not neg:
        return float("nan")
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def events() -> pd.DataFrame:
    ev = pd.read_csv(config.RAW_DIR / "validation_events.csv", parse_dates=["event_date"])
    ev["firm"] = ev["id"].where(ev["id"] != "DBL_FY22", "DBL")
    return ev


def evaluate(scores: pd.DataFrame, value_col: str = "cdps", higher_is_riskier: bool = True,
             flag: float = FLAG) -> tuple[pd.DataFrame, dict]:
    ev = events()
    s = scores.copy()
    s["_v"] = s[value_col] if higher_is_riskier else -s[value_col]
    thr = flag if higher_is_riskier else -flag
    rows, pos = [], []
    for _, e in ev[ev["group"].isin(["stress", "internal"])].iterrows():
        g = s[(s["id"] == e["firm"]) & (s["public_from"] <= e["event_date"])].sort_values("period")
        if g.empty or g[value_col].isna().all():
            rows.append({"event": e["id"], "firm": e["firm"], "event_date": e["event_date"].date(),
                         "last_fy_before": None, "value": None, "hit": None, "lead_days": None,
                         "note": "no data before event"})
            continue
        g = g[g[value_col].notna()]
        last = g.iloc[-1]
        hit = bool(last["_v"] >= thr)
        lead, first_fy = None, None
        if hit:
            run_ = g[::-1]
            first = last
            for _, r in run_.iterrows():
                if r["_v"] >= thr:
                    first = r
                else:
                    break
            lead = (e["event_date"] - first["public_from"]).days
            first_fy = first["fy"]
        pos += g.tail(2)["_v"].tolist()
        rows.append({"event": e["id"], "firm": e["firm"], "event_date": e["event_date"].date(),
                     "last_fy_before": last["fy"], "value": round(float(last[value_col]), 2),
                     "band": last.get("band") if value_col == "cdps" else None,
                     "hit": hit, "first_flag_fy": first_fy, "lead_days": lead,
                     "prior_fy_value": round(float(g.iloc[-2][value_col]), 2) if len(g) > 1 else None})
    evt = pd.DataFrame(rows)
    ctrl = s[s["id"].isin(ev.loc[ev["group"] == "control", "firm"]) & s[value_col].notna()]
    neg = ctrl["_v"].tolist()
    scored = evt[evt["hit"].notna()]
    m = {"events_scored": int(len(scored)), "hits": int(scored["hit"].sum()),
         "hit_rate": round(scored["hit"].mean(), 4) if len(scored) else None,
         "median_lead_days": float(np.nanmedian(scored.loc[scored["hit"], "lead_days"].astype(float)))
         if scored["hit"].any() else None,
         "control_firm_years": int(len(ctrl)), "false_alarms": int((ctrl["_v"] >= thr).sum()),
         "false_alarm_rate": round(float((ctrl["_v"] >= thr).mean()), 4) if len(ctrl) else None,
         "auc": round(auc(pos, neg), 4), "positives": len(pos), "negatives": len(neg)}
    return evt, m


def run() -> dict:
    p = summary_panel()
    ind = indicators(p)
    ind.to_csv(config.PROCESSED_DIR / "backtest_indicators.csv", index=False)
    sc = score(ind)
    sc.to_csv(config.PROCESSED_DIR / "backtest_scores.csv", index=False)
    evt, m = evaluate(sc)
    evt.to_csv(config.PROCESSED_DIR / "backtest_events.csv", index=False)
    bench = [("CDPS (frozen v1.0)", m)]
    joined = sc.merge(ind[["id", "fy", "LS4", "LS5", "EQ3"]], on=["id", "fy"])
    for name, col, hi, thr in [("Altman Z'' alone (distress zone, bias-adjusted)", "LS4", False, 1.10),
                               ("Ohlson O probability alone (>= 0.50)", "LS5", True, 0.50),
                               ("Beneish M alone (>= -1.78)", "EQ3", True, -1.78)]:
        _, mm = evaluate(joined, col, hi, thr)
        bench.append((name, mm))
    met = pd.DataFrame([{"model": n, **mm} for n, mm in bench])
    met.to_csv(config.PROCESSED_DIR / "backtest_metrics.csv", index=False)
    return {"stage": "backtest", "status": "ok", "hit_rate": m["hit_rate"], "auc": m["auc"],
            "false_alarm_rate": m["false_alarm_rate"], "median_lead_days": m["median_lead_days"]}


if __name__ == "__main__":  # pragma: no cover
    print(run())
