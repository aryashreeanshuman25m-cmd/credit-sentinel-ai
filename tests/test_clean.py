"""Phase 3 tests: panels, EPC adjustments, integrity checks and no look-ahead (Tracker steps 3.1-3.3)."""
import numpy as np
import pandas as pd
import pytest

from pipeline import clean, config

P = config.PROCESSED_DIR


@pytest.fixture(scope="module")
def built():
    res = clean.run()
    return {
        "res": res,
        "annual": pd.read_csv(P / "panel_annual.csv"),
        "half": pd.read_csv(P / "panel_halfyear.csv"),
        "quarter": pd.read_csv(P / "panel_quarterly.csv"),
        "val": pd.read_csv(P / "panel_validation.csv"),
        "checks": pd.read_csv(P / "checks_log.csv"),
        "log": pd.read_csv(P / "cleaning_log.csv"),
    }


def row(df, cid, fy):
    return df[(df["id"] == cid) & (df["fy"] == fy)].iloc[0]


def test_stage_ok_and_no_unexplained_differences(built):
    assert built["res"]["status"] == "ok"
    st = built["checks"]["status"]
    assert (st == "fail").sum() == 0
    assert set(st.unique()) <= {"pass", "explained", "info"}
    # every explained difference carries its reason
    assert built["checks"].loc[st == "explained", "note"].notna().all()


def test_panel_shape_and_labels(built):
    a = built["annual"]
    assert len(a) == 60 and a["id"].nunique() == 5
    assert set(a["fy"]) == {f"FY{y:02d}" for y in range(15, 27)}
    assert a.loc[a["fy"] >= "FY22", "has_detail"].all()


def test_filing_tie_out_sample_size(built):
    c = built["checks"]
    assert (c["check"].str.startswith("C9")).sum() >= 100


def test_exceptional_split_matches_filing(built):
    d = row(built["annual"], "DBL", "FY26")
    assert d["exceptional_source"] == "filing"
    assert d["exceptional_items"] == pytest.approx(880.46, abs=0.01)
    assert d["other_income_ordinary"] == pytest.approx(515.6, abs=1.0)      # filed other income 515.62
    a = row(built["annual"], "ASHOKA", "FY26")
    assert a["exceptional_items"] == pytest.approx(2143.67, abs=0.01)


def test_finance_cost_on_filed_basis(built):
    k = row(built["annual"], "KEC", "FY26")
    assert k["interest"] == pytest.approx(663, abs=1)          # filed finance cost 663.60
    assert k["interest_vendor"] == pytest.approx(872, abs=1)
    assert k["revenue"] - k["opex"] == pytest.approx(k["ebitda"], abs=1)
    assert k["icr"] == pytest.approx(k["ebitda"] / k["interest"], rel=1e-3)


def test_ratio_identities(built):
    a = built["annual"].dropna(subset=["ccc_incl_ca"])
    assert np.allclose(a["ccc_incl_ca"], a["dso_incl_ca"] + a["dio"] - a["dpo"], atol=1e-6)
    a = built["annual"].dropna(subset=["net_debt"])
    assert np.allclose(a["net_debt"], a["total_debt_incl_leases"] - a["cash_and_sti"], atol=1e-6)


def test_quarterly_balance_sheet_has_no_look_ahead(built):
    q = built["quarter"]
    assert (pd.to_datetime(q["bs_date"]) <= pd.to_datetime(q["period"])).all()
    sep = q[q["period"] == "2026-09-30"].set_index("id")
    for cid in ["DBL", "KEC", "KPIL", "ASHOKA", "PNCINFRA"]:
        assert sep.loc[cid, "bs_source"] == "half-year filing"
        assert int(sep.loc[cid, "bs_age_months"]) == 0


def test_winsorised_copies_stay_inside_raw_range(built):
    a = built["annual"][built["annual"]["has_detail"]]
    for c in clean.WINSOR_VARS:
        raw = a[c].replace([np.inf, -np.inf], np.nan).dropna()
        w = a[c + "_w"].replace([np.inf, -np.inf], np.nan).dropna()
        assert w.min() >= raw.min() - 1e-9 and w.max() <= raw.max() + 1e-9


def test_validation_panel(built):
    v = built["val"]
    assert v["id"].nunique() == 8 and (v["basis"] == "standalone").all()


def test_every_adjustment_is_logged(built):
    rules = set(built["log"]["rule"])
    assert {"A1", "A2", "A3", "A7", "M1", "M2"} <= rules
