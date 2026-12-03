"""Unit tests for the CDPS scoring engine (pipeline/scoring.py)."""
import pytest

from pipeline import scoring


def test_anchor_score_linear_and_clipped():
    # higher-is-riskier (Net debt / EBITDA: good 1.0, bad 5.0)
    assert scoring.anchor_score(1.0, 1.0, 5.0) == 0
    assert scoring.anchor_score(3.0, 1.0, 5.0) == 50
    assert scoring.anchor_score(9.0, 1.0, 5.0) == 100
    assert scoring.anchor_score(0.2, 1.0, 5.0) == 0
    # higher-is-safer (ICR: good 5.0, bad 1.5)
    assert scoring.anchor_score(5.0, 5.0, 1.5) == 0
    assert scoring.anchor_score(1.5, 5.0, 1.5) == 100
    assert scoring.anchor_score(3.25, 5.0, 1.5) == pytest.approx(50)
    assert scoring.anchor_score(None, 1.0, 5.0) is None


def test_percentile_risk_direction():
    peers = [1.0, 2.0, 3.0, 4.0]
    assert scoring.percentile_risk(5.0, peers, good=1.0, bad=5.0) == 100   # riskiest leverage
    assert scoring.percentile_risk(0.5, peers, good=1.0, bad=5.0) == 0
    assert scoring.percentile_risk(0.5, peers, good=5.0, bad=1.5) == 100   # weakest coverage
    assert scoring.percentile_risk(2.0, [1.0, 2.0], good=1.0, bad=5.0) is None  # too few peers


def test_peer_blend_applies_only_where_configured():
    # LS1 has peer_blend true: 0.7 * 50 + 0.3 * 100 = 65
    assert scoring.indicator_score("LS1", 3.0, peers=[1.0, 1.5, 2.0]) == pytest.approx(65)
    # EQ3 (Beneish) is absolute only
    assert scoring.indicator_score("EQ3", -2.0, peers=[-3.0, -2.8, -2.6]) == pytest.approx(50)


def _all(score):
    from pipeline import config
    return {c: score for c in config.indicator_specs()}


def test_cdps_uniform_scores_and_bands():
    r = scoring.compute_cdps(_all(20.0))
    assert r.base == pytest.approx(20) and r.add_on == 0 and r.band == "Low"
    r = scoring.compute_cdps(_all(60.0))
    assert r.base == pytest.approx(60) and r.add_on == 10 and r.final == pytest.approx(70)
    assert r.band == "Elevated"


def test_convergence_three_pillars():
    s = _all(10.0)
    for c in s:
        if c[:2] in ("EQ", "CF", "LS"):
            s[c] = 60.0
    r = scoring.compute_cdps(s)
    # base = 0.25*60 + 0.25*60 + 0.20*60 + 0.20*10 + 0.10*10 = 45; +5 add-on
    assert r.base == pytest.approx(45) and r.add_on == 5 and r.final == pytest.approx(50)


def test_knock_out_floor():
    r = scoring.compute_cdps(_all(10.0), active_knock_outs=["KO4"])
    assert r.final == 56 and r.band == "Elevated"
    r = scoring.compute_cdps(_all(10.0), active_knock_outs=["KO4", "KO1"])
    assert r.final == 76 and r.band == "High"


def test_missing_pillar_reweighted():
    s = {c: 40.0 for c in _all(0) if not c.startswith("MK")}
    r = scoring.compute_cdps(s)
    assert r.final == pytest.approx(40)
    assert r.pillars["MK"].score is None and r.pillars["MK"].low_confidence


def test_trajectory_and_decision_notching():
    assert scoring.trajectory(62, 55) == "Deteriorating"
    assert scoring.trajectory(50, 58) == "Improving"
    assert scoring.trajectory(50, 52) == "Stable"
    assert scoring.trajectory(50, None) == "Insufficient history"
    d = scoring.decision("Moderate", "Deteriorating", [])
    assert d["applied_band"] == "Elevated" and d["action"] == "Renew at existing limits"
    assert scoring.decision("Elevated", "Improving", ["KO4"])["applied_band"] == "Elevated"
