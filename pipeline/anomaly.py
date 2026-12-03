"""A3 anomaly detection (Tracker step 5.3; build prompt P14).

Two complementary detectors run on the same feature panel:

* Isolation Forest (scikit-learn) on robust-scaled features. Its anomaly score is turned
  into a percentile within the pooled panel; the latest-period percentile is indicator FR8
  (anchors 0.50 -> 0.95 in config/anchors.yaml).
* Robust z-scores, z = (x - median) / (1.4826 * MAD), computed per feature on the pooled
  panel. They explain *why* an observation is unusual: the three features with the largest
  risk-side z are reported as the top contributors.

The forest is fitted on *risk-oriented* z (signed so that positive = riskier, favourable
deviations floored at zero), so an unusually strong company is not flagged. The plain
two-sided forest is kept as a diagnostic column.

Panels
  quarterly  data/processed/panel_quarterly.csv (+ analysis_quarterly.csv), universe only,
             TTM P&L with the latest filed balance sheet (half-yearly, carried forward).
  annual     summary (Screener) basis for the universe and the back-test firms, used by
             pipeline/backtest.py with an expanding window (fit on years <= t only).

Outputs  data/processed/anomalies.csv (quarterly, one row per company-quarter)
         data/processed/anomaly_features.csv (robust z by feature, for the explanation panel)

The model is unsupervised. A high percentile means "unusual relative to this panel", which
is a prompt to investigate, not evidence of misstatement.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from ._stage import ok, pending

SEED = 42
N_TREES = 300
Z_CLIP = 6.0

# +1: higher value = riskier; -1: lower value = riskier
Q_DIRECTION = {"ebitda_margin_ttm": -1, "pat_margin_ttm": -1, "icr_ebit_ttm": -1,
               "other_income_share_pbt_ttm": 1, "nd_ebitda_ttm": 1, "dso_ttm": 1, "debt_to_nw": 1,
               "yoy_revenue": -1}
A_DIRECTION = {"cfo_pat": -1, "cfo_ebitda": -1, "accruals_ta": 1, "other_income_share_pbt": 1,
               "ebitda_margin": -1, "icr_ebit": -1, "debt_ebitda": 1, "debtor_days": 1, "wc_days": 1,
               "rev_growth": -1}

Q_FEATURES = {
    "ebitda_margin_ttm": "EBITDA margin (TTM)",
    "pat_margin_ttm": "PAT margin (TTM)",
    "icr_ebit_ttm": "EBIT / finance cost (TTM)",
    "other_income_share_pbt_ttm": "Other income share of PBT (TTM)",
    "nd_ebitda_ttm": "Net debt / EBITDA (TTM)",
    "dso_ttm": "Receivables incl. contract assets / revenue (days, TTM)",
    "debt_to_nw": "Borrowings / net worth",
    "yoy_revenue": "Revenue growth (quarter, YoY)",
}

A_FEATURES = {
    "cfo_pat": "CFO / PAT",
    "cfo_ebitda": "CFO / EBITDA",
    "accruals_ta": "(PAT - CFO) / total assets",
    "other_income_share_pbt": "Other income share of PBT",
    "ebitda_margin": "EBITDA margin",
    "icr_ebit": "EBIT / interest",
    "debt_ebitda": "Borrowings / EBITDA",
    "debtor_days": "Debtor days",
    "wc_days": "Working-capital days",
    "rev_growth": "Revenue growth",
}


def _div(a, b):
    a = pd.to_numeric(a, errors="coerce")
    b = pd.to_numeric(b, errors="coerce")
    with np.errstate(divide="ignore", invalid="ignore"):
        out = a / b
    return out.where(b.abs() > 1e-9)


def robust_z(df: pd.DataFrame) -> pd.DataFrame:
    """Robust z per column, clipped to +/- Z_CLIP. Columns with zero MAD fall back to the IQR."""
    out = pd.DataFrame(index=df.index)
    for c in df.columns:
        x = pd.to_numeric(df[c], errors="coerce")
        med = x.median()
        mad = (x - med).abs().median() * 1.4826
        if not mad or np.isnan(mad):
            q1, q3 = x.quantile(0.25), x.quantile(0.75)
            mad = (q3 - q1) / 1.349 if q3 > q1 else np.nan
        out[c] = ((x - med) / mad).clip(-Z_CLIP, Z_CLIP) if mad and not np.isnan(mad) else 0.0
    return out


def isolation_scores(z: pd.DataFrame, seed: int = SEED) -> pd.Series:
    """Isolation Forest anomaly score (higher = more anomalous) on robust-scaled, median-imputed features."""
    from sklearn.ensemble import IsolationForest

    x = z.fillna(0.0).to_numpy()
    if len(x) < 8:
        return pd.Series(np.nan, index=z.index)
    model = IsolationForest(n_estimators=N_TREES, contamination="auto", random_state=seed)
    model.fit(x)
    return pd.Series(-model.score_samples(x), index=z.index)


def percentile(s: pd.Series) -> pd.Series:
    """Share of the panel with a score at or below each value (0-1)."""
    return s.rank(pct=True, method="max")


def top_contributors(zrow: pd.Series, labels: dict, k: int = 3) -> str:
    z = zrow.dropna()
    z = z[z.abs() >= 1.0]
    z = z.reindex(z.abs().sort_values(ascending=False).index)[:k]
    return "; ".join(f"{labels.get(c, c)} (z {v:+.1f})" for c, v in z.items())


def risk_oriented(z: pd.DataFrame, direction: dict) -> pd.DataFrame:
    """Sign each robust z so that positive = riskier, then floor favourable deviations at zero.

    A plain Isolation Forest is two-sided: an unusually *strong* interest cover is as
    "anomalous" as a weak one. For a credit early-warning signal only the risk side counts.
    """
    out = pd.DataFrame(index=z.index)
    for c in z.columns:
        out[c] = (z[c] * direction.get(c, 1)).clip(lower=0)
    return out


def quarterly_features() -> pd.DataFrame:
    q = pd.read_csv(config.PROCESSED_DIR / "panel_quarterly.csv")
    a = pd.read_csv(config.PROCESSED_DIR / "analysis_quarterly.csv")
    q = q.merge(a[["id", "period", "yoy_revenue", "ebitda_margin_ttm", "icr_ebit_ttm",
                   "other_income_share_pbt_ttm"]], on=["id", "period"], how="left")
    f = q[["id", "period", "quarter"]].copy()
    f["ebitda_margin_ttm"] = q["ebitda_margin_ttm"]
    f["pat_margin_ttm"] = _div(q["pat_ttm"], q["revenue_ttm"])
    f["icr_ebit_ttm"] = q["icr_ebit_ttm"]
    f["other_income_share_pbt_ttm"] = q["other_income_share_pbt_ttm"]
    f["nd_ebitda_ttm"] = _div(q["net_debt"], q["ebitda_ttm"])
    f["dso_ttm"] = _div(q["rec_incl_ca"], q["revenue_ttm"]) * 365
    f["debt_to_nw"] = _div(q["borrowings"], q["net_worth"])
    f["yoy_revenue"] = q["yoy_revenue"]
    # keep periods with TTM P&L (first TTM quarter needs four filed quarters)
    return f[f["ebitda_margin_ttm"].notna()].reset_index(drop=True)


def score_panel(f: pd.DataFrame, feats: dict, direction: dict, seed: int = SEED) -> pd.DataFrame:
    """Score every row of `f`. FR8 uses the risk-oriented forest; the two-sided one is kept for diagnosis."""
    z = robust_z(f[list(feats)])
    zr = risk_oriented(z, direction)
    out = f[[c for c in f.columns if c not in feats]].copy()
    out["if_score"] = isolation_scores(zr, seed).round(6)
    out["if_percentile"] = percentile(out["if_score"]).round(4)
    out["if_score_two_sided"] = isolation_scores(z, seed).round(6)
    out["if_percentile_two_sided"] = percentile(out["if_score_two_sided"]).round(4)
    out["max_risk_z"] = zr.max(axis=1).round(3)
    out["n_features"] = f[list(feats)].notna().sum(axis=1)
    out["top_contributors"] = [top_contributors(zr.loc[i].replace(0, np.nan), feats) for i in z.index]
    zz = z.add_prefix("z_").round(3)
    return pd.concat([out, zz], axis=1)


def annual_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Summary-basis annual features; `panel` needs id, fy and Screener-style columns."""
    p = panel.sort_values(["id", "fy"]).copy()
    ta = p["total_assets_implied"] if "total_assets_implied" in p else p["total_assets"]
    f = p[["id", "fy"]].copy()
    f["cfo_pat"] = _div(p["cfo"], p["pat"].where(p["pat"] > 0))
    f["cfo_ebitda"] = _div(p["cfo"], p["ebitda"].where(p["ebitda"] > 0))
    f["accruals_ta"] = _div(p["pat"] - p["cfo"], ta)
    f["other_income_share_pbt"] = _div(p["other_income_reported"], p["pbt"].where(p["pbt"] > 0))
    f["ebitda_margin"] = _div(p["ebitda"], p["revenue"])
    f["icr_ebit"] = _div(p["pbt"] + p["interest"], p["interest"])
    f["debt_ebitda"] = _div(p["borrowings"], p["ebitda"].where(p["ebitda"] > 0))
    f["debtor_days"] = p["debtor_days_trade"]
    f["wc_days"] = p["wc_days_screener"]
    f["rev_growth"] = p.groupby("id")["revenue"].pct_change(fill_method=None)
    # loss-making years: ratios on a non-positive base are set to the riskiest observed value
    for c in ("cfo_pat", "cfo_ebitda", "debt_ebitda"):
        worst = f[c].min() if c != "debt_ebitda" else f[c].max()
        base = p["pat"] if c == "cfo_pat" else p["ebitda"]
        f.loc[(base <= 0) & f[c].isna(), c] = worst
    return f


def expanding_annual_scores(f: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """For each fiscal year t, fit on all firm-years <= t and keep the scores of year t (no look-ahead)."""
    years = sorted(f["fy"].unique())
    rows = []
    for t in years:
        sub = f[f["fy"] <= t].reset_index(drop=True)
        if len(sub) < 20:
            continue
        s = score_panel(sub, A_FEATURES, A_DIRECTION, seed)
        rows.append(s[s["fy"] == t])
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def run() -> dict:
    path = config.PROCESSED_DIR / "panel_quarterly.csv"
    if not path.exists():
        return pending("anomaly", "5.3", "waiting for panel_quarterly.csv")
    f = quarterly_features()
    out = score_panel(f, Q_FEATURES, Q_DIRECTION)
    out.to_csv(config.PROCESSED_DIR / "anomalies.csv", index=False)
    latest = out.sort_values("period").groupby("id").tail(1)
    fr8 = latest[["id", "period", "if_percentile", "top_contributors"]].rename(
        columns={"if_percentile": "FR8_value"})
    fr8.to_csv(config.PROCESSED_DIR / "anomaly_latest.csv", index=False)
    return ok("anomaly", rows=len(out), companies=out["id"].nunique(),
              note=f"latest quarter {latest['period'].max()}")


if __name__ == "__main__":  # pragma: no cover
    print(run())
