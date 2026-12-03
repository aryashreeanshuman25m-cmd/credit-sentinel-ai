"""Phase 2 data-integrity tests: every collected file parses, balances and carries a source."""
import pandas as pd
import pytest

from pipeline import config, ingest_events, ingest_screener

UNIVERSE = ["DBL", "PNCINFRA", "ASHOKA", "KEC", "KPIL"]


def test_screener_dumps_parse_and_balance():
    result = ingest_screener.run()
    assert result["status"] == "ok"
    assert sorted(result["companies"]) == sorted(UNIVERSE)
    assert result["bs_failures"] == 0


def test_twelve_years_and_thirteen_quarters_per_company():
    long = pd.read_csv(config.PROCESSED_DIR / "fundamentals_long.csv")
    for cid in UNIVERSE:
        g = long[long.id == cid]
        sales_a = g[(g.metric == "Sales") & (g.period_type == "annual")]
        sales_q = g[(g.metric == "Sales") & (g.period_type == "quarterly")]
        assert len(sales_a) == 12, cid
        assert len(sales_q) == 13, cid


@pytest.mark.parametrize("name", list(ingest_events.REGISTERS))
def test_registers_have_sources(name):
    df = ingest_events.load(name)
    assert len(df) > 0
    assert df["source"].notna().all()


def test_validation_files_balance():
    for f in sorted((config.RAW_DIR / "validation").glob("*_standalone_*.csv")):
        d = pd.read_csv(f).set_index("Metric")
        liab = d.loc[["Equity Capital", "Reserves", "Borrowings", "Other Liabilities"]].sum()
        assert (liab - d.loc["Total Liabilities"]).abs().max() <= 3, f.name


def test_pledge_fraction_in_range():
    p = ingest_events.latest_pledge().dropna()
    assert ((p >= 0) & (p <= 1)).all()
    assert p["DBL"] == pytest.approx(0.1416)
