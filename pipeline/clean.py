"""Standardisation and integrity checks (Tracker steps 3.1-3.3).

Planned: Rs crore, FY labels, consolidated basis; contract assets added to receivables;
exceptional items separated; lease liabilities in debt; balance-sheet and cash-flow
tie-outs; half-yearly balance-sheet carry-forward for quarterly scoring.
Output: data/processed/panel_annual.csv, panel_halfyear.csv, panel_quarterly.csv.
"""
from ._stage import pending


def run() -> dict:
    return pending("clean", "3.1-3.3")
