"""Phase 6-7 logic: alerts, what-if, covenant tests, peer archetypes, snapshot (Tracker 6.4-6.8, 7.2)."""
from __future__ import annotations

import pandas as pd
import pytest

from pipeline import alerts, config, decision, peers, snapshot

HAS_DATA = (config.PROCESSED_DIR / "cdps_latest.csv").exists()


def _snap(rows):
    return pd.DataFrame(rows, columns=["id", "cdps", "band", "knock_outs"])


def test_alert_rules():
    prev = _snap([("A", 40, "Moderate", None), ("B", 50, "Moderate", None), ("C", 20, "Low", "")])
    cur = _snap([("A", 46, "Moderate", None), ("B", 57, "Elevated", "KO4"), ("C", 21, "Low", "")])
    out = pd.DataFrame(alerts.compare(prev, cur, "2026-12-05", "2026-12-04"))
    rules = set(zip(out["id"], out["rule"], strict=True))
    assert ("A", "MOVE") in rules and ("B", "BAND") in rules and ("B", "KO") in rules
    assert not any(out["id"] == "C")
    assert out.loc[(out["id"] == "B") & (out["rule"] == "BAND"), "severity"].iloc[0] == "high"


def test_alerts_rebuild_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "HISTORY_DIR", tmp_path)
    _snap([("A", 40, "Moderate", None)]).to_csv(tmp_path / "cdps_2026-06-01.csv", index=False)
    _snap([("A", 41, "Moderate", None)]).to_csv(tmp_path / "cdps_2026-12-03.csv", index=False)
    _snap([("A", 47, "Moderate", None)]).to_csv(tmp_path / "cdps_2026-12-04.csv", index=False)
    _snap([("A", 99, "High", None)]).to_csv(tmp_path / "cdps_2099-01-01.csv", index=False)   # future: ignored
    a1 = alerts.build("2026-12-04")
    a2 = alerts.build("2026-12-04")
    assert a1.equals(a2)
    assert set(a1["rule"]) == {"MOVE", "QTR"}
    assert (a1["date"] <= "2026-12-04").all()
    new = alerts.new_alerts(a1.iloc[:0], a1)
    assert len(new) == 2 and "MOVE" in alerts.note(new)
    assert alerts.new_alerts(a1, a1).empty


@pytest.mark.skipif(not HAS_DATA, reason="needs pipeline outputs")
def test_what_if_reproduces_and_responds():
    lat = pd.read_csv(config.PROCESSED_DIR / "cdps_latest.csv").set_index("id")
    for cid in lat.index:
        base = decision.what_if(cid, {})
        assert base["cdps"] == pytest.approx(lat.loc[cid, "cdps"], abs=0.01)     # no change = same score
    worse = decision.what_if("DBL", {"LS1": 9.0, "LS2": 0.5, "CF1": -0.2})
    better = decision.what_if("DBL", {"LS1": 1.0, "LS2": 6.0, "CF1": 0.9})
    assert worse["cdps"] > lat.loc["DBL", "cdps"] > better["cdps"]
    assert decision.what_if("PNCINFRA", {"LS1": 0.0})["cdps"] >= 56            # KO4 floor holds


@pytest.mark.skipif(not HAS_DATA, reason="needs pipeline outputs")
def test_covenant_tests_and_triggers():
    ct = decision.covenant_tests("DBL")
    lev = ct[ct["indicator"] == "LS1"].iloc[0]
    v = pd.read_csv(config.PROCESSED_DIR / "cdps_indicators.csv").query("id=='DBL' and code=='LS1'")["value"].iloc[0]
    assert lev["status"] == ("Breach" if v > 3.0 else "Within")
    assert set(ct["status"]) <= {"Within", "Breach", "No data", "Borrower data needed"}
    mon = decision.monitoring_status("PNCINFRA")
    assert mon.loc[mon["trigger"] == "Any knock-out trigger", "status"].iloc[0] == "Triggered"
    doc = decision.memo_docx("DBL")
    assert doc[:2] == b"PK" and len(doc) > 5000


def test_archetypes_and_stance():
    r = pd.Series({"pillar_EQ": 20, "pillar_CF": 70, "pillar_LS": 60, "pillar_FR": 30, "pillar_MK": 10,
                   "knock_outs": None, "band": "Elevated", "trajectory": "Stable", "applied_band": "Elevated"})
    assert peers.archetype(r) == "Leverage-stretched + Cash-flow strained"
    assert peers.stance(r) == "Contain"
    g = r.copy()
    g[["pillar_CF", "pillar_LS"]] = [10, 10]
    g["band"], g["applied_band"] = "Low", "Low"
    assert peers.archetype(g) == "Resilient" and peers.stance(g) == "Grow"


@pytest.mark.skipif(not HAS_DATA, reason="needs pipeline outputs")
def test_peer_table_and_snapshot():
    t = peers.table()
    assert list(t["rank"]) == list(range(1, len(t) + 1)) and t["cdps"].is_monotonic_increasing
    assert len(peers.differentiators()) == 6
    html = snapshot.build()
    assert html.startswith("<!DOCTYPE html>") and "data:image/png;base64," in html
    assert "<script" not in html and "AIza" not in html and "http://" not in html


def test_analyst_override_is_read():
    o = decision.override("DBL")
    assert o is not None and "no enhancement" in o["override_action"]
    assert decision.override("KPIL") is None
