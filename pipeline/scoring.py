"""CDPS scoring engine (Guideline §4.4; Tracker step 5.4).

Pure functions, driven entirely by config/anchors.yaml and config/weights.yaml,
so the Excel Data & Calculation Workbook can replicate every number.

Pipeline:  indicator values -> absolute scores -> (peer blend) -> pillar scores
           -> base CDPS -> + convergence add-on -> knock-out floor -> band, trajectory
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import config


def _is_missing(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def anchor_score(value: float | None, good: float, bad: float) -> float | None:
    """Linear 0-100 risk score between the 0-risk (good) and 100-risk (bad) anchors."""
    if _is_missing(value):
        return None
    if good == bad:
        raise ValueError("good and bad anchors must differ")
    s = 100.0 * (value - good) / (bad - good)
    return max(0.0, min(100.0, s))


def percentile_risk(value: float | None, peers: list[float], good: float, bad: float) -> float | None:
    """Peer-relative risk score 0-100: share of peer values that are safer than `value`.

    Direction comes from the anchors: if bad > good, higher values are riskier.
    Ties count half. Returns None if value missing or fewer than 3 peer values.
    """
    vals = [p for p in peers if not _is_missing(p)]
    if _is_missing(value) or len(vals) < 3:
        return None
    riskier_is_higher = bad > good
    safer = sum(1 for p in vals if (p < value if riskier_is_higher else p > value))
    ties = sum(1 for p in vals if p == value)
    return 100.0 * (safer + 0.5 * ties) / len(vals)


def indicator_score(code: str, value: float | None, peers: list[float] | None = None,
                    specs: dict | None = None) -> float | None:
    """Final 0-100 score for one indicator, applying the 70/30 peer blend where configured.

    `specs` overrides the anchors in config/anchors.yaml (used by calibration experiments)."""
    spec = (specs or config.indicator_specs())[code]
    absolute = anchor_score(value, spec["good"], spec["bad"])
    if absolute is None or not spec.get("peer_blend") or not peers:
        return absolute
    peer = percentile_risk(value, peers, spec["good"], spec["bad"])
    if peer is None:
        return absolute
    blend = config.weights()["peer_blend"]
    return blend["absolute_share"] * absolute + blend["peer_share"] * peer


@dataclass
class PillarResult:
    code: str
    score: float | None
    coverage: float
    low_confidence: bool
    indicator_scores: dict[str, float | None] = field(default_factory=dict)


def pillar_score(pillar: str, scores: dict[str, float | None]) -> PillarResult:
    """Equal-weight mean of available indicator scores (pro-rata re-weighting for gaps)."""
    codes = list(config.anchors()["pillars"][pillar]["indicators"].keys())
    available = [scores.get(c) for c in codes if scores.get(c) is not None]
    coverage = len(available) / len(codes)
    min_cov = config.weights()["pillar_min_coverage"]
    value = sum(available) / len(available) if available else None
    return PillarResult(pillar, value, coverage, coverage < min_cov, {c: scores.get(c) for c in codes})


def convergence_add_on(pillar_scores: dict[str, float | None]) -> int:
    rule = config.weights()["convergence"]
    firing = sum(1 for v in pillar_scores.values() if v is not None and v >= rule["threshold"])
    table = {int(k): v for k, v in rule["add_on"].items()}
    return table.get(firing, 0)


def knock_out_floor(active: list[str]) -> int:
    kos = config.weights()["knock_outs"]
    return max([kos[k]["floor"] for k in active if k in kos], default=0)


def band(score: float) -> str:
    for b in config.weights()["bands"]:
        if score <= b["upper"]:
            return b["name"]
    return config.weights()["bands"][-1]["name"]


def trajectory(current: float, two_quarters_ago: float | None) -> str:
    if two_quarters_ago is None:
        return "Insufficient history"
    rule = config.weights()["trajectory"]
    delta = current - two_quarters_ago
    if delta >= rule["deteriorating_if_delta_at_least"]:
        return "Deteriorating"
    if delta <= rule["improving_if_delta_at_most"]:
        return "Improving"
    return "Stable"


@dataclass
class CDPSResult:
    base: float
    add_on: int
    floor: int
    final: float
    band: str
    pillars: dict[str, PillarResult]
    contributions: dict[str, float]
    knock_outs: list[str]


def solvency_floor(pillars: dict[str, PillarResult], rule: dict | None) -> int:
    """Floor from the solvency rule (calibration C3): a weak Leverage & Solvency pillar alone puts
    the borrower at least in the Elevated band, as rating methodologies cap a rating for weak
    leverage and coverage regardless of other factors."""
    if not rule:
        return 0
    r = pillars.get(rule["pillar"])
    return rule["floor"] if r is not None and r.score is not None and r.score >= rule["threshold"] else 0


def compute_cdps(indicator_scores: dict[str, float | None], active_knock_outs: list[str] | None = None,
                 pillar_weights: dict[str, float] | None = None, floor_rule: dict | None | str = "config") -> CDPSResult:
    """Aggregate indicator scores into the final CDPS for one company-period.

    `pillar_weights` overrides config/weights.yaml (used by calibration and sensitivity runs);
    `floor_rule=None` switches the solvency floor off (calibration experiments)."""
    w = pillar_weights or config.weights()["pillar_weights"]
    pillars = {p: pillar_score(p, indicator_scores) for p in w}
    avail = {p: r.score for p, r in pillars.items() if r.score is not None}
    if not avail:
        raise ValueError("no pillar has data")
    total_w = sum(w[p] for p in avail)
    # pro-rata across pillars too, so a missing pillar does not drag the score to zero
    contributions = {p: w[p] / total_w * s for p, s in avail.items()}
    base = sum(contributions.values())
    add = convergence_add_on({p: r.score for p, r in pillars.items()})
    kos = active_knock_outs or []
    rule = config.weights().get("solvency_floor") if floor_rule == "config" else floor_rule
    sf = solvency_floor(pillars, rule)
    floor = max(knock_out_floor(kos), sf)
    if sf and sf >= knock_out_floor(kos) and base + add < sf:
        kos = kos + ["SF"]
    final = min(100.0, max(base + add, floor))
    return CDPSResult(round(base, 2), add, floor, round(final, 2), band(final), pillars,
                      {p: round(v, 2) for p, v in contributions.items()}, kos)


def decision(result_band: str, trajectory_label: str, knock_outs: list[str]) -> dict:
    """Map band and trajectory to the decision matrix; deterioration moves one notch stricter."""
    order = [b["name"] for b in config.weights()["bands"]]
    idx = order.index(result_band)
    if trajectory_label == "Deteriorating":
        idx = min(idx + 1, len(order) - 1)
    elif trajectory_label == "Improving" and not knock_outs:
        idx = max(idx - 1, 0)
    applied = order[idx]
    return {"applied_band": applied, **config.weights()["decision_matrix"][applied],
            "note": config.weights()["pricing_disclaimer"]}


def indicator_contributions(res: CDPSResult, pillar_weights: dict[str, float] | None = None) -> dict[str, float]:
    """Points each indicator adds to the base CDPS: pillar weight (re-normalised over available pillars)
    times the indicator score, divided by the number of scored indicators in that pillar.
    The contributions sum to `res.base`."""
    w = pillar_weights or config.weights()["pillar_weights"]
    avail = {p: r for p, r in res.pillars.items() if r.score is not None}
    total_w = sum(w[p] for p in avail)
    out: dict[str, float] = {}
    for p, r in avail.items():
        scored = {c: v for c, v in r.indicator_scores.items() if v is not None}
        for c, v in scored.items():
            out[c] = w[p] / total_w * v / len(scored)
    return out


def top_drivers(contrib: dict[str, float], k: int = 3) -> list[str]:
    return [c for c, _ in sorted(contrib.items(), key=lambda kv: kv[1], reverse=True)[:k]]


def covenants_for(drivers: list[str]) -> list[dict]:
    """Covenants from config/covenants.yaml whose driver indicators include any of `drivers`."""
    return [c for c in config.covenants()["covenants"] if set(c["drivers"]) & set(drivers)]
