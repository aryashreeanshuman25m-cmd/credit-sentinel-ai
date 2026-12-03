"""Weight calibration and sensitivity (Tracker step 5.5; build prompt P15).

Decision rule written before the comparison was run (Guideline §4.7): a candidate replaces the
expert baseline only if, on the back-test, it raises AUC *and* does not raise the false-alarm
rate, and it has a stated economic rationale. Label-tuned parameters are also checked with
leave-one-event-out (LOEO) so that the reported hit rate is not purely in-sample.

Experiments
  E1  pillar weights: expert 25/25/20/20/10 vs equal vs entropy (unsupervised) vs leverage tilt
  E2  LS5 Ohlson anchors 0.10/0.50 vs sector-calibrated 0.20/0.60
  E3  solvency floor: CDPS >= 56 when the Leverage & Solvency pillar is >= threshold (60-75 tested)
  E4  +/- 5 pp sensitivity of each pillar weight on the latest universe CDPS (tornado)
Outputs data/processed/calibration_candidates.csv, calibration_floor.csv, calibration_loeo.csv,
        calibration_sensitivity.csv, calibration_entropy.csv
"""
from __future__ import annotations

import copy

import numpy as np
import pandas as pd

from . import backtest, config, scoring

PILLARS = ["EQ", "CF", "LS", "FR", "MK"]
EXPERT = {"EQ": 0.25, "CF": 0.25, "LS": 0.20, "FR": 0.20, "MK": 0.10}
FLOOR_GRID = [60, 65, 70, 75]


def entropy_weights(m: pd.DataFrame) -> pd.Series:
    """Entropy weight method: pillars whose scores vary more across firm-years get more weight."""
    x = m.dropna() + 1e-9
    p = x / x.sum()
    e = -(p * np.log(p)).sum() / np.log(len(x))
    d = 1 - e
    return d / d.sum()


def specs_with(**over) -> dict:
    s = copy.deepcopy(config.indicator_specs())
    for code, (good, bad) in over.items():
        s[code] = {**s[code], "good": good, "bad": bad}
    return s


def apply_floor(scores: pd.DataFrame, threshold: float | None, floor: float = 56) -> pd.DataFrame:
    s = scores.copy()
    if threshold is not None:
        m = s["pillar_LS"] >= threshold
        s.loc[m, "cdps"] = s.loc[m, "cdps"].clip(lower=floor)
        s["band"] = s["cdps"].apply(scoring.band)
    return s


def _metrics(scores: pd.DataFrame) -> dict:
    _, m = backtest.evaluate(scores)
    return {k: m[k] for k in ("events_scored", "hits", "hit_rate", "median_lead_days", "control_firm_years",
                              "false_alarms", "false_alarm_rate", "auc")}


def leave_one_event_out(base_scores: pd.DataFrame) -> pd.DataFrame:
    """Choose the floor threshold on five events (max hits minus false alarms, ties to the higher
    threshold), then test it on the held-out event."""
    ev = backtest.events()
    stress = ev[ev["group"].isin(["stress", "internal"])]
    rows = []
    for _, held in stress.iterrows():
        best, best_val = None, -1e9
        for t in FLOOR_GRID:
            s = apply_floor(base_scores, t)
            evt, m = backtest.evaluate(s)
            train = evt[(evt["event"] != held["id"]) & evt["hit"].notna()]
            val = train["hit"].sum() - m["false_alarms"]
            if val > best_val or (val == best_val and t > (best or 0)):
                best, best_val = t, val
        evt, _ = backtest.evaluate(apply_floor(base_scores, best))
        h = evt[evt["event"] == held["id"]].iloc[0]
        rows.append({"held_out": held["id"], "threshold_chosen": best, "held_out_hit": h["hit"],
                     "held_out_value": h["value"], "lead_days": h["lead_days"]})
    return pd.DataFrame(rows)


def sensitivity(ind_latest: pd.DataFrame, kos: dict, weights: dict, specs: dict | None = None) -> pd.DataFrame:
    """Latest CDPS per company when each pillar weight moves +/- 5 pp (others rescaled pro rata)."""
    rows = []
    for cid in sorted(ind_latest["id"].unique()):
        sc = company_scores(ind_latest, cid, specs)
        base = scoring.compute_cdps(sc, kos.get(cid, []), weights).final
        for p in PILLARS:
            for d in (-0.05, 0.05):
                w = dict(weights)
                w[p] = max(0.0, w[p] + d)
                rest = 1 - w[p]
                others = sum(weights[q] for q in PILLARS if q != p)
                for q in PILLARS:
                    if q != p:
                        w[q] = weights[q] / others * rest
                r = scoring.compute_cdps(sc, kos.get(cid, []), w)
                rows.append({"id": cid, "pillar": p, "shift_pp": int(d * 100), "cdps_base": base,
                             "cdps_shifted": r.final, "delta": round(r.final - base, 2),
                             "band_base": scoring.band(base), "band_shifted": r.band})
    return pd.DataFrame(rows)


def company_scores(ind: pd.DataFrame, cid: str, specs: dict | None = None) -> dict:
    g = ind[ind["id"] == cid]
    out = {}
    for _, r in g.iterrows():
        peers = ind[(ind["code"] == r["code"]) & (ind["id"] != cid)]["value"].dropna().tolist()
        v = None if pd.isna(r["value"]) else float(r["value"])
        out[r["code"]] = scoring.indicator_score(r["code"], v, peers, specs)
    return out


def run() -> dict:
    ind = pd.read_csv(config.PROCESSED_DIR / "backtest_indicators.csv", parse_dates=["period", "public_from"])
    base_specs = specs_with(LS5=(0.10, 0.50))
    new_specs = specs_with(LS5=(0.20, 0.60))

    # E1 + E2: weight candidates x LS5 anchors, no floor
    # entropy on the pillar scores of the frozen anchors (weights do not change pillar scores)
    pillar_scores = backtest.score(ind, EXPERT, new_specs, None)
    ent = entropy_weights(pillar_scores[["pillar_EQ", "pillar_CF", "pillar_LS", "pillar_FR"]])
    ent_w = {p: round(float(ent[f"pillar_{p}"]) * 0.9, 4) for p in ["EQ", "CF", "LS", "FR"]} | {"MK": 0.10}
    pd.DataFrame({"pillar": list(ent_w), "entropy_weight": list(ent_w.values()),
                  "expert_weight": [EXPERT[p] for p in ent_w]}).to_csv(
        config.PROCESSED_DIR / "calibration_entropy.csv", index=False)
    cands = {"Expert baseline": EXPERT, "Equal": {p: 0.2 for p in PILLARS}, "Entropy": ent_w,
             "Leverage tilt (adopted)": {"EQ": 0.20, "CF": 0.20, "LS": 0.30, "FR": 0.20, "MK": 0.10}}
    rows, cache = [], {}
    for name, w in cands.items():
        for lab, sp in (("LS5 0.10/0.50", base_specs), ("LS5 0.20/0.60", new_specs)):
            s = backtest.score(ind, w, sp, None)
            cache[(name, lab)] = s
            rows.append({"candidate": name, "ls5_anchors": lab, "floor": "none",
                         **{f"w_{p}": w[p] for p in PILLARS}, **_metrics(s)})
    # E3: solvency floor on the adopted weights and anchors
    adopted = cache[("Leverage tilt (adopted)", "LS5 0.20/0.60")]
    expert_new = cache[("Expert baseline", "LS5 0.20/0.60")]
    frows = []
    for label, s0 in (("Expert weights", expert_new), ("Leverage tilt", adopted)):
        for t in [None] + FLOOR_GRID:
            frows.append({"weights": label, "floor_threshold": t or "none", **_metrics(apply_floor(s0, t))})
    floor = pd.DataFrame(frows)
    final = apply_floor(adopted, 65)
    rows.append({"candidate": "Leverage tilt + solvency floor 65 (frozen v1.0)", "ls5_anchors": "LS5 0.20/0.60",
                 "floor": 65, **{f"w_{p}": cands["Leverage tilt (adopted)"][p] for p in PILLARS},
                 **_metrics(final)})
    pd.DataFrame(rows).to_csv(config.PROCESSED_DIR / "calibration_candidates.csv", index=False)
    floor.to_csv(config.PROCESSED_DIR / "calibration_floor.csv", index=False)
    loeo = leave_one_event_out(adopted)
    loeo.to_csv(config.PROCESSED_DIR / "calibration_loeo.csv", index=False)

    # E4: sensitivity on the latest universe snapshot (frozen config)
    latest = pd.read_csv(config.PROCESSED_DIR / "indicators_latest.csv")
    kos = {}
    kp = config.PROCESSED_DIR / "knockouts.csv"
    if kp.exists():
        k = pd.read_csv(kp)
        kos = k.groupby("id")["ko"].apply(list).to_dict()
    sens = sensitivity(latest, kos, config.weights()["pillar_weights"])
    sens.to_csv(config.PROCESSED_DIR / "calibration_sensitivity.csv", index=False)
    return {"stage": "calibration", "status": "ok", "loeo_hits": int(loeo["held_out_hit"].sum()),
            "band_changes_in_sensitivity": int((sens["band_base"] != sens["band_shifted"]).sum())}


if __name__ == "__main__":  # pragma: no cover
    print(run())
