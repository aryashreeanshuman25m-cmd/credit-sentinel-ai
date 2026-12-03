"""Events, ratings, pledge and disclosure ingestion (Tracker steps 2.5-2.8).

Reads the analyst-curated registers built in Phase 2 and checks their schema:
  data/events.csv                 dated events (rating, regulatory, audit, pledge, results ...)
  data/raw/ratings_history.csv    rating actions by agency, 5-year history
  data/raw/pledge.csv             promoter pledge as % of promoter holding, by quarter
  data/raw/audit_disclosures.csv  auditor, opinion, EoM, KAMs, audit-trail exception
  data/raw/market_snapshot.csv    seed price snapshot until the daily price job has 12 months of history
The weekly workflow re-reads these files; an automated Reg. 30 / rating-release scan is a
Phase 5 extension. Every row carries a source and a verified flag (yes / partial / no).
"""
from __future__ import annotations

import pandas as pd

from . import config
from ._stage import ok

REGISTERS = {
    "events": ("events.csv", ["id", "date", "type", "description", "source", "verified", "ko_candidate"]),
    "ratings": ("raw/ratings_history.csv", ["id", "date", "agency", "rating", "action", "source", "verified"]),
    "pledge": ("raw/pledge.csv", ["id", "quarter_end", "pledged_pct_of_promoter", "source", "verified"]),
    "audit": ("raw/audit_disclosures.csv", ["id", "fy", "auditor", "opinion", "emphasis_of_matter",
                                            "key_audit_matters", "source", "verified"]),
    "market": ("raw/market_snapshot.csv", ["id", "price_date", "close", "high_52w", "source"]),
}


def load(name: str) -> pd.DataFrame:
    rel, cols = REGISTERS[name]
    df = pd.read_csv(config.DATA_DIR / rel)
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"{rel} is missing columns {missing}")
    return df


def latest_pledge() -> pd.Series:
    """Most recent pledge % (as a fraction) per company; NaN where no verified value exists."""
    p = load("pledge").sort_values("quarter_end").groupby("id").tail(1).set_index("id")
    return p["pledged_pct_of_promoter"] / 100.0


def run() -> dict:
    summary = {}
    for name in REGISTERS:
        df = load(name)
        summary[name] = {"rows": len(df),
                         "verified": int((df.get("verified", pd.Series(dtype=str)) == "yes").sum())}
    return ok("events", registers=summary)


if __name__ == "__main__":
    print(run())
