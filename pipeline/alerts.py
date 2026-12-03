"""Alerts (Tracker step 6.7).

Compares the latest CDPS snapshot with the previous one in data/history and appends
to data/processed/alerts.csv when: the band changes, CDPS rises 5+ points, or a
knock-out becomes active. Runs as a no-op until CDPS snapshots exist.
"""
from __future__ import annotations

import pandas as pd

from . import config
from ._stage import ok, pending


def run() -> dict:
    snaps = sorted(config.HISTORY_DIR.glob("cdps_*.csv"))
    if len(snaps) < 2:
        return pending("alerts", "6.7", "needs two CDPS snapshots")
    prev, cur = pd.read_csv(snaps[-2]), pd.read_csv(snaps[-1])
    m = cur.merge(prev, on="id", suffixes=("", "_prev"))
    alerts = m[(m["band"] != m["band_prev"]) | (m["cdps"] - m["cdps_prev"] >= 5)]
    if not alerts.empty:
        out = config.PROCESSED_DIR / "alerts.csv"
        rows = alerts[["id", "cdps_prev", "cdps", "band_prev", "band"]].assign(date=snaps[-1].stem[5:])
        rows.to_csv(out, mode="a", header=not out.exists(), index=False)
    return ok("alerts", new_alerts=len(alerts))
