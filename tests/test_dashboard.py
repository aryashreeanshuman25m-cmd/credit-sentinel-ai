"""Dashboard tests (Tracker step 6.9).

1. Every page runs for every borrower against the committed data, through a strict stand-in for the
   Streamlit API (tests/fake_streamlit.py), and renders within the 3-second budget.
2. Pages degrade gracefully when the processed data is missing (fresh clone before the first run).
3. When streamlit itself is installed (GitHub CI, Streamlit Cloud), Streamlit's own AppTest runs every
   page for every borrower and fails on any exception.
"""
from __future__ import annotations

import importlib.util
import runpy
import shutil
import sys
import time
from pathlib import Path

import pytest

from pipeline import charts, config, exhibits

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
PAGES = [APP / "Home.py"] + sorted((APP / "pages").glob("*.py"))
IDS = config.company_ids()
HAS_DATA = (config.PROCESSED_DIR / "cdps_latest.csv").exists()


@pytest.fixture()
def fake_st(monkeypatch):
    sys.path.insert(0, str(Path(__file__).parent))
    import fake_streamlit as fst

    monkeypatch.setitem(sys.modules, "streamlit", fst)
    monkeypatch.syspath_prepend(str(APP))
    for m in ("common",):
        sys.modules.pop(m, None)
    yield fst
    sys.modules.pop("common", None)


def _run(fst, page: Path, cid: str) -> float:
    fst.reset(cid)
    t = time.perf_counter()
    try:
        runpy.run_path(str(page), run_name="__main__")
    except fst.StopPage:
        pass
    return time.perf_counter() - t


@pytest.mark.skipif(not HAS_DATA, reason="needs pipeline outputs")
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_runs_for_every_borrower(fake_st, page):
    for cid in IDS:
        dt = _run(fake_st, page, cid)
        names = [c[0] for c in fake_st.calls]
        assert "title" in names and "caption" in names, f"{page.stem}/{cid}: header missing"
        assert dt < 3.0, f"{page.stem}/{cid} took {dt:.2f}s"


@pytest.mark.skipif(not HAS_DATA, reason="needs pipeline outputs")
def test_cockpit_answers_the_five_questions(fake_st):
    _run(fake_st, APP / "Home.py", "DBL")
    md = " ".join(str(a[0]) for n, a, _ in fake_st.calls if n == "markdown" and a)
    assert "DBL:" in md and "risk, CDPS" in md and "Action:" in md          # verdict line
    subs = [a[0] for n, a, _ in fake_st.calls if n == "subheader"]
    for s in ("Where the risk sits", "AI insights (verified)", "Top red flags", "Investigate next", "Alerts"):
        assert s in subs
    assert sum(1 for n, *_ in fake_st.calls if n == "image") >= 4


@pytest.mark.skipif(not HAS_DATA, reason="needs pipeline outputs")
def test_every_exhibit_draws_without_error():
    for cid in IDS:
        for name in exhibits.NAMES:
            b = exhibits._draw(name, cid)          # _draw raises, exhibit() would hide errors
            assert b[:8] == b"\x89PNG\r\n\x1a\n"


def test_pages_degrade_without_data(fake_st, tmp_path, monkeypatch):
    """Fresh clone before the first refresh: pages show guidance instead of failing."""
    empty = tmp_path / "data" / "processed"
    empty.mkdir(parents=True)
    monkeypatch.setattr(config, "PROCESSED_DIR", empty)
    monkeypatch.setattr(exhibits, "P", empty)
    import common

    monkeypatch.setattr(common, "ROOT", tmp_path)
    for page in (APP / "Home.py", APP / "pages" / "4_Peer_Benchmarking.py", APP / "pages" / "5_Decision_Desk.py"):
        _run(fake_st, page, "DBL")
        assert any(n == "info" for n, *_ in fake_st.calls), f"{page.stem}: no guidance shown"


def test_empty_chart_is_png():
    assert charts.empty("x")[:4] == b"\x89PNG"


@pytest.mark.skipif(importlib.util.find_spec("streamlit") is None or not HAS_DATA,
                    reason="streamlit not installed (runs in GitHub CI)")
@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_apptest_every_page(page, tmp_path):
    from streamlit.testing.v1 import AppTest

    sys.path.insert(0, str(APP))          # Streamlit puts the main script's folder (app/) on the path
    for cid in IDS:
        at = AppTest.from_file(str(page), default_timeout=60)
        at.session_state["borrower"] = cid
        at.run()
        assert not at.exception, f"{page.stem}/{cid}: {[e.value for e in at.exception]}"
        assert at.selectbox[0].value == cid


def test_snapshot_cleanup_and_ist(tmp_path, monkeypatch):
    from pipeline import score_stage

    monkeypatch.setattr(config, "HISTORY_DIR", tmp_path)
    for d in ("2026-12-01", "2026-12-04", "2099-01-01"):
        (tmp_path / f"cdps_{d}.csv").write_text("id,cdps\n")
    removed = score_stage.drop_future_snapshots("2026-12-04")
    assert removed == ["cdps_2099-01-01.csv"]
    assert len(config.today_ist()) == 10
    shutil.rmtree(tmp_path)
