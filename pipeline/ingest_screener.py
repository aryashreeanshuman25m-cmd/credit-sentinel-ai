"""Fundamentals ingestion (Tracker steps 2.1-2.3).

Planned behaviour: parse Screener.in 'Export to Excel' workbooks placed in
data/raw/exports/<COMPANY>_<YYYYMMDD>.xlsx (sheet 'Data Sheet'), plus half-yearly
balance sheet / cash flow extracted from NSE/BSE results PDFs, into tidy CSVs:
  data/raw/annual_<ID>.csv, data/raw/quarterly_<ID>.csv, data/raw/halfyear_<ID>.csv
Every row carries source, document and access date for the Source Log.
Analyst-downloaded exports are used where automated access is not permitted.
"""
from ._stage import pending


def run() -> dict:
    return pending("fundamentals", "2.1-2.3", "export parser built in Phase 2")
