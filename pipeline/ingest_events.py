"""Events, ratings and shareholding ingestion (Tracker steps 2.5, 2.7, 2.8).

Planned behaviour: weekly scan of exchange announcements (Reg. 30), rating-agency
press releases and shareholding patterns; new items are appended to data/events.csv
with date, type, source URL and a verification flag. Until then the analyst-maintained
data/events.csv is the source of truth.
"""
import pandas as pd

from . import config
from ._stage import ok


def run() -> dict:
    path = config.DATA_DIR / "events.csv"
    df = pd.read_csv(path)
    return ok("events", rows=len(df), verified=int((df["verified"] == "yes").sum()),
              note="automated scan built in Phase 2; register read from data/events.csv")
