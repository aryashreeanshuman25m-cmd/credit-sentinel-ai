"""Phase 4 tests: ratio suite, forensic and distress models, Benford, disclosure rubric (Tracker steps 4.1-4.8)."""
import math

import numpy as np
import pandas as pd
import pytest

from pipeline import clean, config, disclosure, forensic, ratios, run_pipeline

P = config.PROCESSED_DIR


@pytest.fixture(scope="module")
def built():
    clean.run()
    out = {"ratios": ratios.run(), "forensic": forensic.run(), "disclosure": disclosure.run()}
    out["annual"] = pd.read_csv(P / "analysis_annual.csv")
    out["bridge"] = pd.read_csv(P / "profit_bridge.csv")
    out["models"] = pd.read_csv(P / "models_annual.csv")
    out["benford"] = pd.read_csv(P / "benford_summary.csv")
    out["disc"] = pd.read_csv(P / "disclosure_flags.csv")
    out["snap"] = pd.read_csv(P / "indicators_phase4.csv")
    out["val"] = pd.read_csv(P / "models_validation.csv")
    return out


def row(df, cid, fy):
    return df[(df["id"] == cid) & (df["fy"] == fy)].iloc[0]


def test_stages_ok(built):
    for k in ("ratios", "forensic", "disclosure"):
        assert built[k]["status"] == "ok"
    assert "disclosure" in run_pipeline.MODES["results"]


def test_profit_bridge_sums_to_pbt(built):
    b = built["bridge"]
    assert b["check_sum"].abs().max() <= clean.TOL_CR            # Screener rounding only
    d = row(b, "DBL", "FY26")
    assert d["core_operating_pbt"] == pytest.approx(65.0, abs=0.5)  # 1,766 - 298 - 1,403
    assert d["exceptional_items"] == pytest.approx(880.46, abs=0.01)


def test_roce_and_dupont_identities(built):
    a = built["annual"].dropna(subset=["roce", "ebit_margin", "capital_turnover"])
    assert np.allclose(a["roce"], a["ebit_margin"] * a["capital_turnover"], atol=1e-4)
    d = built["annual"].dropna(subset=["roe", "pat_margin", "asset_turnover", "equity_multiplier"])
    assert np.allclose(d["roe"], d["pat_margin"] * d["asset_turnover"] * d["equity_multiplier"], atol=1e-4)


def _two_year(**cols):
    base = {"id": ["X", "X"], "period": ["2025-03-31", "2026-03-31"], "fy": ["FY25", "FY26"]}
    return pd.DataFrame({**base, **{k: [v, v] for k, v in cols.items()}})


def test_beneish_neutral_firm_gives_intercept_plus_weights():
    v = _two_year(REC=100.0, SALES=1000.0, COGSD=700.0, CA=500.0, PPE=300.0, LTINV=50.0, TA=1000.0, DEP=30.0, SGA=50.0,
                  CL=400.0, LTD=100.0, NI=80.0, CFO=80.0)
    m = forensic.beneish(v, "D").iloc[1]
    expected = -4.84 + 0.920 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 + 0.0 - 0.327
    assert m["benD_M"] == pytest.approx(expected, abs=1e-9)
    assert m["benD_M_zone"] == "unlikely"


def test_altman_and_ohlson_formulas():
    v = _two_year(CA=600.0, CL=400.0, TA=1000.0, RE=200.0, EBIT=100.0, EQ=300.0, TL=700.0, NI=50.0, DEP=20.0,
                  DEFL=174.2)
    z = forensic.altman(v, "D").iloc[1]
    assert z["altD_Z"] == pytest.approx(6.56 * 0.2 + 3.26 * 0.2 + 6.72 * 0.1 + 1.05 * 300 / 700, abs=1e-9)
    o = forensic.ohlson(v, "D", 4.10).iloc[1]
    size = math.log(1000 * 10 / (174.2 / 4.10) / 7.50)
    expected = (-1.32 - 0.407 * size + 6.03 * 0.7 - 1.43 * 0.2 + 0.0757 * (400 / 600) - 2.37 * 0.05
                - 1.83 * (70 / 700) + 0.285 * 0 - 0.521 * 0)
    assert o["ohlD_O"] == pytest.approx(expected, abs=1e-9)
    assert 0 < o["ohlD_P"] < 1


def test_model_ranges_on_universe(built):
    m = built["models"]
    for col, lo, hi in [("pioD_F", 0, 9), ("pioS_F", 0, 8), ("mon_C", 0, 6), ("ohlD_P", 0, 1), ("dec_prob", 0, 1)]:
        s = m[col].dropna()
        assert len(s) and s.between(lo, hi).all(), col
    d = m.dropna(subset=["dec_F"])
    assert np.allclose(d["dec_F"], d["dec_prob"] / forensic.DECHOW_UNCOND, rtol=1e-3)
    assert set(m.loc[m["has_detail"] & (m["fy"] >= "FY23"), "benD_M"].notna()) == {True}
    assert row(m, "DBL", "FY26")["altD_Z"] == pytest.approx(3.21, abs=0.01)    # Phase 3 value preserved


def test_retained_earnings_rule_fixes_ashoka(built):
    p = forensic.load_inputs()
    dv = forensic.detail_vars(p)
    ash = dv[(dv["id"] == "ASHOKA") & (dv["fy"] == "FY26")].iloc[0]
    assert ash["RE"] > 5000            # other equity 6,439 - securities premium 749 (vendor retained line: 77.7)


def test_benford_expected_mad_and_perfect_sample():
    assert forensic.mad_expected(400) == pytest.approx(0.0118, abs=0.0005)
    assert forensic.mad_expected(2000) < forensic.mad_expected(400)
    counts = np.round(forensic.BENFORD_P * 10000).astype(int)
    digits = pd.Series(np.repeat(np.arange(1, 10), counts))
    t = forensic.benford_test(digits)
    assert t["mad"] < 0.0005 and t["chi2"] < 1 and t["conformity_nigrini"] == "close"


def test_benford_summary(built):
    b = built["benford"]
    pooled = b[b["scope"].str.startswith("pooled FY")]
    assert set(pooled["id"]) == set(config.company_ids())
    assert (pooled["n"] >= 300).all()
    assert pooled["p_sim"].between(0, 1).all()


def test_fr7_rubric():
    assert disclosure.fr7({"opinion": "qualified"})[0] == 100
    assert disclosure.fr7({"opinion": "unmodified", "emphasis_of_matter": "Note 57 matter"})[0] == 50
    assert disclosure.fr7({"opinion": "unmodified", "emphasis_of_matter": "none", "caro_vii_undisputed_overdue": 2.0})[0] == 50
    assert disclosure.fr7({"opinion": "unmodified", "emphasis_of_matter": "none", "kam_credit_asset_quality": "yes"})[0] == 25
    assert disclosure.fr7({"opinion": "unmodified", "emphasis_of_matter": "none"})[0] == 0


def test_disclosure_flags(built):
    d = built["disc"].set_index("id")
    assert d.loc["DBL", "FR5_rpt_intensity"] == pytest.approx((1120.4393 + 399.1152) / 6829.11, abs=1e-4)
    assert d.loc["DBL", "FR6_contingent_to_nw"] == pytest.approx(1485.56 / 6829.11, abs=1e-4)
    assert d.loc["KEC", "KO4_review"] == "yes"
    assert not d["KO1_modified_opinion"].any()


def test_snapshot_covers_phase4_indicators(built):
    s = built["snap"]
    codes = {c for c in config.indicator_specs() if c[:2] in ("EQ", "CF", "LS", "FR") and c != "FR8"}
    assert codes <= set(s["code"])
    assert s["abs_score"].dropna().between(0, 100).all()


def test_validation_models_summary_basis(built):
    v = built["val"]
    assert v["id"].nunique() == 8
    assert v["altS_Z"].notna().sum() > 50
