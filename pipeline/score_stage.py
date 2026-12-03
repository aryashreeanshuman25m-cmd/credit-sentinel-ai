"""Scoring stage: indicator values -> CDPS snapshot (Tracker step 5.4).

Input  data/processed/indicators_latest.csv   columns: id, code, value
       data/processed/knockouts.csv (optional) columns: id, ko
Output data/processed/cdps_latest.csv and data/history/cdps_<YYYY-MM-DD>.csv
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from . import config, scoring
from ._stage import ok, pending

IND = config.PROCESSED_DIR / "indicators_latest.csv"
KO = config.PROCESSED_DIR / "knockouts.csv"


def _previous(cid: str) -> float | None:
    """CDPS from the snapshot closest to ~2 quarters (182 days) ago, if any."""
    snaps = sorted(config.HISTORY_DIR.glob("cdps_*.csv"))
    target = pd.Timestamp(date.today()) - pd.Timedelta(days=182)
    best = None
    for s in snaps:
        d = pd.Timestamp(s.stem[5:])
        if d <= target:
            best = s
    if best is None:
        return None
    df = pd.read_csv(best)
    row = df[df["id"] == cid]
    return float(row["cdps"].iloc[0]) if not row.empty else None


def run() -> dict:
    if not IND.exists():
        return pending("score", "5.4", "waiting for indicators_latest.csv from Phases 2-4")
    ind = pd.read_csv(IND)
    kos = pd.read_csv(KO) if KO.exists() else pd.DataFrame(columns=["id", "ko"])
    rows = []
    for cid, g in ind.groupby("id"):
        values = dict(zip(g["code"], g["value"], strict=True))
        scores = {}
        for code, v in values.items():
            peers = ind[(ind["code"] == code) & (ind["id"] != cid)]["value"].tolist()
            scores[code] = scoring.indicator_score(code, v, peers)
        active = kos[kos["id"] == cid]["ko"].tolist()
        res = scoring.compute_cdps(scores, active)
        traj = scoring.trajectory(res.final, _previous(cid))
        dec = scoring.decision(res.band, traj, active)
        rows.append({"id": cid, "cdps": res.final, "base": res.base, "add_on": res.add_on,
                     "floor": res.floor, "band": res.band, "trajectory": traj,
                     "action": dec["action"], "applied_band": dec["applied_band"],
                     **{f"pillar_{p}": r.score for p, r in res.pillars.items()},
                     "knock_outs": ";".join(active)})
    out = pd.DataFrame(rows)
    config.ensure_dirs()
    out.to_csv(config.PROCESSED_DIR / "cdps_latest.csv", index=False)
    out.to_csv(config.HISTORY_DIR / f"cdps_{date.today().isoformat()}.csv", index=False)
    return ok("score", companies=len(out))
