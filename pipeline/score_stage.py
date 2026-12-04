"""Scoring stage: indicators -> CDPS, drivers, decision (Tracker step 5.4; A4).

Inputs   data/processed/indicators_latest.csv, indicators_annual.csv (pipeline/indicators.py)
         data/raw/ko_decisions.csv (analyst decisions on knock-out reviews)
Outputs  data/processed/knockouts.csv        active knock-outs with the rule and evidence
         data/processed/cdps_latest.csv       one row per company: score, band, trajectory, decision
         data/processed/cdps_indicators.csv   company x indicator: value, scores, contribution
         data/processed/cdps_annual.csv       FY22-FY26 history on the detail basis
         data/history/cdps_<YYYY-MM-DD>.csv   dated snapshot used for trajectory and alerts
"""
from __future__ import annotations

import pandas as pd

from . import config, indicators, scoring
from ._stage import ok, pending

IND = config.PROCESSED_DIR / "indicators_latest.csv"


def knock_outs(as_of: str) -> pd.DataFrame:
    """Rule-based knock-outs KO1-KO6 plus analyst decisions recorded in ko_decisions.csv."""
    rows = []
    dfl = config.PROCESSED_DIR / "disclosure_flags.csv"
    if dfl.exists():
        d = pd.read_csv(dfl)
        for _, r in d.iterrows():
            if str(r.get("KO1_modified_opinion")).lower() in ("true", "yes", "1"):
                rows.append({"id": r["id"], "ko": "KO1", "reason": "modified audit opinion", "source": "disclosure_flags"})
            if str(r.get("KO5_auditor_resignation")).lower() in ("true", "yes", "1"):
                rows.append({"id": r["id"], "ko": "KO5", "reason": "auditor resignation", "source": "disclosure_flags"})
    rh = pd.read_csv(config.RAW_DIR / "ratings_history.csv", parse_dates=["date"])
    t = pd.Timestamp(as_of)
    rh = rh[(rh["date"] <= t) & (rh["date"] > t - pd.Timedelta(days=365))]
    for _, r in rh.iterrows():
        g = indicators.rating_grade(r["rating"])
        if g == "D":
            rows.append({"id": r["id"], "ko": "KO2", "reason": f"{r['agency']} D rating {r['date'].date()}",
                         "source": "ratings_history"})
        elif g in indicators.SUB_IG:
            rows.append({"id": r["id"], "ko": "KO3", "reason": f"{r['agency']} {r['rating']} {r['date'].date()}",
                         "source": "ratings_history"})
    pl = indicators.pledge_latest(as_of)
    for cid, v in pl.items():
        if v > 0.5:
            rows.append({"id": cid, "ko": "KO6", "reason": f"promoter pledge {v:.0%}", "source": "pledge"})
    dec = config.RAW_DIR / "ko_decisions.csv"
    if dec.exists():
        for _, r in pd.read_csv(dec).iterrows():
            if r["decision"] == "active":
                rows.append({"id": r["id"], "ko": r["ko"], "reason": r["reason"], "source": "ko_decisions (analyst)"})
    return pd.DataFrame(rows, columns=["id", "ko", "reason", "source"]).drop_duplicates(["id", "ko"])


def score_cross_section(ind: pd.DataFrame, kos: dict[str, list[str]]) -> tuple[list[dict], list[dict]]:
    specs = config.indicator_specs()
    company_rows, ind_rows = [], []
    for cid, g in ind.groupby("id"):
        scores = {}
        for _, r in g.iterrows():
            code = r["code"]
            v = None if pd.isna(r["value"]) else float(r["value"])
            peers = ind[(ind["code"] == code) & (ind["id"] != cid)]["value"].dropna().tolist()
            spec = specs[code]
            absolute = scoring.anchor_score(v, spec["good"], spec["bad"])
            peer = scoring.percentile_risk(v, peers, spec["good"], spec["bad"]) if spec.get("peer_blend") else None
            scores[code] = scoring.indicator_score(code, v, peers)
            ind_rows.append({"id": cid, "code": code, "name": spec["name"], "pillar": spec["pillar"],
                             "value": v, "period": r.get("period"), "absolute_score": absolute,
                             "peer_percentile": peer, "score": scores[code], "source": r.get("source")})
        res = scoring.compute_cdps(scores, kos.get(cid, []))
        contrib = scoring.indicator_contributions(res)
        for row in ind_rows:
            if row["id"] == cid:
                row["contribution"] = round(contrib.get(row["code"], 0.0), 3)
        drivers = scoring.top_drivers(contrib)
        company_rows.append({"id": cid, "res": res, "drivers": drivers, "contrib": contrib})
    return company_rows, ind_rows


def annual_cdps() -> pd.DataFrame:
    h = pd.read_csv(config.PROCESSED_DIR / "indicators_annual.csv")
    rows = []
    for fy, g in h.groupby("fy"):
        out, _ = score_cross_section(g.rename(columns={"fy": "period"}), {})
        for c in out:
            r = c["res"]
            rows.append({"id": c["id"], "fy": fy, "cdps": r.final, "base": r.base, "add_on": r.add_on,
                         "floor": r.floor, "band": r.band,
                         **{f"pillar_{p}": (round(x.score, 2) if x.score is not None else None)
                            for p, x in r.pillars.items()},
                         "indicators_scored": sum(v is not None for x in r.pillars.values()
                                                  for v in x.indicator_scores.values())})
    return pd.DataFrame(rows).sort_values(["id", "fy"]).reset_index(drop=True)


def previous(cid: str, as_of: str, annual: pd.DataFrame) -> tuple[float | None, str]:
    """CDPS about two quarters back: a dated snapshot >= 182 days old if one exists, else the
    prior fiscal-year CDPS from the annual history (labelled as such)."""
    target = pd.Timestamp(as_of) - pd.Timedelta(days=182)
    best = None
    for s in sorted(config.HISTORY_DIR.glob("cdps_*.csv")):
        try:
            d = pd.Timestamp(s.stem[5:])
        except ValueError:
            continue
        if d <= target:
            best = s
    if best is not None:
        df = pd.read_csv(best)
        row = df[df["id"] == cid]
        if not row.empty:
            return float(row["cdps"].iloc[0]), f"snapshot {best.stem[5:]}"
    a = annual[(annual["id"] == cid) & (annual["fy"] == "FY25")]
    if not a.empty:
        return float(a["cdps"].iloc[0]), "FY25 annual CDPS (no snapshot >= 182 days old yet)"
    return None, "none"


def drop_future_snapshots(as_of: str) -> list[str]:
    """Delete history snapshots dated after `as_of` (e.g. one written by a machine whose clock
    ran ahead); they would otherwise be treated as the latest snapshot by trajectory and alerts."""
    removed = []
    for s in config.HISTORY_DIR.glob("cdps_*.csv"):
        if s.stem[5:] > as_of:
            s.unlink()
            removed.append(s.name)
    return removed


def run() -> dict:
    if not IND.exists():
        return pending("score", "5.4", "waiting for indicators_latest.csv")
    as_of = config.today_ist()
    drop_future_snapshots(as_of)
    ind = pd.read_csv(IND)
    ko = knock_outs(as_of)
    ko.to_csv(config.PROCESSED_DIR / "knockouts.csv", index=False)
    kos = ko.groupby("id")["ko"].apply(list).to_dict()
    annual = annual_cdps()
    annual.to_csv(config.PROCESSED_DIR / "cdps_annual.csv", index=False)
    comp, ind_rows = score_cross_section(ind, kos)
    names = {c["id"]: c["name"] for c in config.universe()["companies"]}
    rows = []
    for c in comp:
        res = c["res"]
        prev, basis = previous(c["id"], as_of, annual)
        traj = scoring.trajectory(res.final, prev)
        dec = scoring.decision(res.band, traj, res.knock_outs)
        cov = scoring.covenants_for(c["drivers"])
        rows.append({"id": c["id"], "name": names.get(c["id"], c["id"]), "as_of": as_of,
                     "model_version": config.weights()["model_version"],
                     "cdps": res.final, "base": res.base, "add_on": res.add_on, "floor": res.floor,
                     "band": res.band, "previous_cdps": prev, "trajectory_basis": basis, "trajectory": traj,
                     "applied_band": dec["applied_band"], "action": dec["action"],
                     "limit_stance": dec["limit_stance"], "pricing": dec["pricing"],
                     "monitoring": dec["monitoring"], "covenant_set": dec["covenants"],
                     **{f"pillar_{p}": (round(r.score, 2) if r.score is not None else None)
                        for p, r in res.pillars.items()},
                     **{f"coverage_{p}": round(r.coverage, 2) for p, r in res.pillars.items()},
                     **{f"contribution_{p}": v for p, v in res.contributions.items()},
                     "low_confidence_pillars": ";".join(p for p, r in res.pillars.items() if r.low_confidence),
                     "knock_outs": ";".join(res.knock_outs),
                     "top_drivers": ";".join(c["drivers"]),
                     "covenants": ";".join(x["id"] for x in cov)})
    out = pd.DataFrame(rows)
    config.ensure_dirs()
    out.to_csv(config.PROCESSED_DIR / "cdps_latest.csv", index=False)
    pd.DataFrame(ind_rows).to_csv(config.PROCESSED_DIR / "cdps_indicators.csv", index=False)
    out.to_csv(config.HISTORY_DIR / f"cdps_{as_of}.csv", index=False)
    return ok("score", companies=len(out), note="; ".join(f"{r.id} {r.cdps:.0f} {r.band}" for r in out.itertuples()))


if __name__ == "__main__":  # pragma: no cover
    print(run())
