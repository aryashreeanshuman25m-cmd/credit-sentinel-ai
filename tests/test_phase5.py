"""Tests for the Phase 5 AI modules and the CDPS engine (Tracker steps 5.1-5.9)."""
import json

import numpy as np
import pandas as pd
import pytest

from pipeline import ai_extract, ai_memo, ai_textflags, anomaly, backtest, config, guard, indicators, scoring


# ---------------------------------------------------------------- A1 extraction
def test_amount_parsing_and_units():
    assert ai_extract.parse_amount("67,243.75") == pytest.approx(67243.75)
    assert ai_extract.parse_amount("-") == 0.0
    assert ai_extract.parse_amount(None) is None
    assert ai_extract.unit_factor("(Rs in Lakhs)") == 0.01
    assert ai_extract.unit_factor("INR in crores") == 1.0


def test_related_total_excludes_others_and_converts_lakh():
    block = {"unit_as_printed": "In Lakhs", "subsidiaries": "57,042.00", "joint_ventures": None,
             "others_not_related_party": "500"}
    assert ai_extract.related_total(block) == pytest.approx(570.42)


def test_other_matter_is_not_emphasis_of_matter():
    assert not ai_extract.eom_present(["Other Matter: reliance on other auditors"])
    assert ai_extract.eom_present(["Other Matter: x"], guarded=False)
    assert ai_extract.eom_present(["Government agency investigation (Note 62)"])


def test_period_guard_rejects_wrong_year():
    rec = {"id": "DBL", "fy_end_of_report": "2025-03-31", "key_audit_matters": [], "emphasis_of_matter_topics": []}
    assert not ai_extract.normalise(rec)["period_ok"]


def test_a1_meets_accuracy_target_on_accepted_fields():
    _, acc, summ = ai_extract.evaluate(ai_extract.load_runs())
    final = summ[summ["run"] == "C"].iloc[0]
    assert final["guarded_accuracy_accepted"] >= 0.95


# ---------------------------------------------------------------- A2 text flags
@pytest.mark.parametrize("text,cat,pol", [
    ("Total debt to PBILDT climbed to 4.60x from 2.98x, weakening debt coverage.", "LEV", "neg"),
    ("Liquidity is strong, with Rs 1,299 crore in cash.", "LIQ", "pos"),
    ("Lenders confirmed delayed debt payments.", "DSV", "neg"),
    ("Operating margin fell to 5.4% from 7.0%.", "PRO", "neg"),
])
def test_lexicon_examples(text, cat, pol):
    assert ai_textflags.lexicon_classify(text) == (cat, pol)


def test_kappa_and_macro_f1_bounds():
    a = pd.Series(["LEV", "LIQ", "LEV", "GOV"])
    assert ai_textflags.kappa(a, a) == pytest.approx(1.0)
    assert ai_textflags.macro_f1(a, a) == pytest.approx(1.0)


# ---------------------------------------------------------------- A3 anomaly
def test_risk_orientation_floors_favourable_side():
    z = pd.DataFrame({"icr": [2.0, -3.0], "debt": [2.0, -1.0]})
    r = anomaly.risk_oriented(z, {"icr": -1, "debt": 1})
    assert r.loc[0, "icr"] == 0 and r.loc[1, "icr"] == 3.0
    assert r.loc[0, "debt"] == 2.0 and r.loc[1, "debt"] == 0


def test_robust_z_is_median_centred():
    z = anomaly.robust_z(pd.DataFrame({"x": [1, 2, 3, 4, 100]}))
    assert z["x"].iloc[2] == 0
    assert z["x"].iloc[4] == anomaly.Z_CLIP


# ---------------------------------------------------------------- A4 engine
def _uniform(v):
    return {c: v for c in config.indicator_specs()}


def test_contributions_sum_to_base():
    sc = _uniform(40.0)
    sc["LS1"], sc["EQ4"], sc["MK2"] = 90.0, 80.0, None
    res = scoring.compute_cdps(sc)
    assert sum(scoring.indicator_contributions(res).values()) == pytest.approx(res.base, abs=0.02)


def test_solvency_floor_applies_and_can_be_switched_off():
    sc = _uniform(10.0)
    for c in ("LS1", "LS2", "LS3", "LS4", "LS5", "LS6"):
        sc[c] = 90.0
    res = scoring.compute_cdps(sc)
    assert res.final >= 56 and "SF" in res.knock_outs
    off = scoring.compute_cdps(sc, floor_rule=None)
    assert off.final < 56


def test_frozen_weights_sum_to_one_and_version():
    w = config.weights()
    assert sum(w["pillar_weights"].values()) == pytest.approx(1.0)
    assert w["model_version"].startswith("1.")


def test_mk4_rubric():
    row = lambda r, a, o="": pd.Series({"rating": r, "action": a, "outlook_watch": o})  # noqa: E731
    assert indicators.mk4_action_score(row("AA+", "placed on watch", "Rating Watch Negative")) == 60
    assert indicators.mk4_action_score(row("A+", "downgraded", "Stable")) == 80
    assert indicators.mk4_action_score(row("BB+", "downgraded", "Negative")) == 100
    assert indicators.mk4_action_score(row("AA+", "upgraded", "Stable")) == 0
    assert indicators.mk4_action_score(row("A", "reaffirmed", "Stable")) == 20


def test_covenants_follow_drivers():
    ids = {c["id"] for c in scoring.covenants_for(["LS1", "EQ4"])}
    assert ids == {"COV_LEV", "COV_PROCEEDS"}


# ---------------------------------------------------------------- back-test
def test_auc_definition():
    assert backtest.auc([3, 4], [1, 2]) == 1.0
    assert backtest.auc([1], [1]) == 0.5
    assert np.isnan(backtest.auc([], [1]))


def test_backtest_meets_frozen_results():
    m = pd.read_csv(config.PROCESSED_DIR / "backtest_metrics.csv").iloc[0]
    assert m["hit_rate"] >= 0.8 and m["false_alarm_rate"] <= 0.10 and m["auc"] >= 0.8


# ---------------------------------------------------------------- A5 / A6 guard
def test_guard_reads_numbers_inside_strings():
    facts = {"threshold": "Net debt / EBITDA <= 3.0x; DSCR >= 1.3x"}
    assert guard.check_numbers("DSCR at least 1.3x", facts).passed


def test_dual_run_agreement():
    s, d = guard.dual_run_agreement({"ids": ["A", "B"], "band": "High"}, {"ids": ["A"], "band": "High"})
    assert d["band"] == 1.0 and d["ids"] == 0.5 and s == pytest.approx(0.75)


def test_memo_guard_catches_invented_number_and_wrong_direction():
    facts = json.loads((config.PROCESSED_DIR / "facts" / "DBL.json").read_text())
    good = json.loads((config.RAW_DIR / "ai" / "a5_runs" / "DBL_A.json").read_text())
    ok_, _ = ai_memo.check(good, facts, "t", "P16", "test")
    assert ok_
    bad = dict(good, memo=good["memo"] + " Revenue rose to Rs 9,999 Cr.")
    ok_, rows = ai_memo.check(bad, facts, "t", "P16", "test")
    assert not ok_
    assert any(r["check"] == "numeric" and r["result"] == "fail" for r in rows)
    assert any(r["check"] == "direction" and r["result"] == "fail" for r in rows)
