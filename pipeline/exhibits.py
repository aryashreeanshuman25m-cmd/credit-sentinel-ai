"""Named exhibits: load the processed data for one borrower and draw the chart (PNG bytes).

Used by the Streamlit pages (cached per borrower) and by the static snapshot, so both show the same
picture. `exhibit(name, cid)` never raises for missing data: it returns a small "no data" image.
"""
from __future__ import annotations

import json

import pandas as pd

from . import charts, config

P = config.PROCESSED_DIR


def _csv(name: str, base=P) -> pd.DataFrame | None:
    p = base / name
    if not p.exists():
        return None
    try:
        return pd.read_csv(p)
    except pd.errors.ParserError:
        return pd.read_csv(p, engine="python", on_bad_lines="skip")


def _one(df: pd.DataFrame | None, cid: str) -> pd.DataFrame | None:
    return None if df is None else df[df["id"] == cid]


def latest_row(cid: str) -> pd.Series | None:
    d = _csv("cdps_latest.csv")
    if d is None or cid not in set(d["id"]):
        return None
    return d.set_index("id").loc[cid].rename(cid)


def narrative(cid: str) -> dict:
    p = P / "narratives.json"
    return json.loads(p.read_text(encoding="utf-8")).get(cid, {}) if p.exists() else {}


def _draw(name: str, cid: str) -> bytes:
    if name in ("gauge", "pillars", "trend", "ranking", "scatter"):
        lat = _csv("cdps_latest.csv")
        if lat is None or cid not in set(lat["id"]):
            return charts.empty("Scores appear after the first scoring run.")
        row = lat.set_index("id").loc[cid]
        row["id"] = cid
        if name == "gauge":
            return charts.gauge(float(row["cdps"]), row["band"])
        if name == "pillars":
            return charts.pillar_bars(row)
        if name == "ranking":
            return charts.ranking(lat, cid)
        if name == "scatter":
            return charts.peer_scatter(lat, cid)
        ann = _one(_csv("cdps_annual.csv"), cid)
        if ann is None or ann.empty:
            return charts.empty("No annual CDPS history yet.")
        return charts.cdps_trend(ann, row, _one(_csv("events.csv", config.DATA_DIR), cid))
    if name == "drivers":
        d = _one(_csv("cdps_indicators.csv"), cid)
        return charts.empty("No indicator scores yet.") if d is None or d.empty else charts.drivers_bar(d)
    if name == "heatmap":
        d = _csv("cdps_indicators.csv")
        return charts.empty("No indicator scores yet.") if d is None else charts.heatmap(d)
    if name == "bridge":
        d = _one(_csv("profit_bridge.csv"), cid)
        return charts.empty("No profit bridge yet.") if d is None or d.empty else charts.profit_bridge(d)
    if name == "mscore":
        d = _one(_csv("models_annual.csv"), cid)
        return charts.empty("No M-score yet.") if d is None or d.empty else charts.mscore(d)
    if name == "benford":
        d = _one(_csv("benford_summary.csv"), cid)
        d = None if d is None else d[d["scope"].astype(str).str.startswith("pooled")]
        return charts.empty("No Benford test yet.") if d is None or d.empty else charts.benford(d.iloc[0])
    if name in ("cash", "wc"):
        d = _one(_csv("analysis_annual.csv"), cid)
        if d is None or d.empty:
            return charts.empty("No annual analysis yet.")
        return charts.cash_conversion(d) if name == "cash" else charts.wc_days(d)
    if name == "halfyear":
        return charts.halfyear_cfo(_one(_csv("panel_halfyear.csv"), cid))
    if name == "leverage":
        q, aq = _one(_csv("panel_quarterly.csv"), cid), _one(_csv("analysis_quarterly.csv"), cid)
        return charts.empty("No quarterly panel yet.") if q is None or aq is None or q.empty else charts.leverage_ttm(q, aq)
    if name == "distress":
        d = _one(_csv("models_annual.csv"), cid)
        return charts.empty("No distress models yet.") if d is None or d.empty else charts.distress(d)
    if name == "auc":
        d = _csv("backtest_metrics.csv")
        return charts.empty("No back-test yet.") if d is None else charts.backtest_auc(d)
    raise KeyError(name)


NAMES = ["gauge", "pillars", "trend", "drivers", "ranking", "scatter", "heatmap", "bridge", "mscore", "benford",
         "cash", "wc", "halfyear", "leverage", "distress", "auc"]


def exhibit(name: str, cid: str) -> bytes:
    try:
        return _draw(name, cid)
    except KeyError:
        raise
    except Exception as exc:  # noqa: BLE001 - a broken chart must not break the page
        return charts.empty(f"Chart unavailable ({type(exc).__name__}).")
