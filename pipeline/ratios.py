"""Ratio suite, cash-flow and earnings-quality analysis (Tracker steps 4.1-4.4).

Planned outputs per company-period: common-size and growth, liquidity, solvency,
coverage (ICR, cash DSCR), efficiency (DSO incl. contract assets, DIO, DPO, CCC),
profitability (EBITDA margin, ROCE decomposition), CFO/PAT, CFO/EBITDA, FCF margin,
Sloan accruals, non-operating share of PBT, CFO volatility.
"""
from ._stage import pending


def run() -> dict:
    return pending("ratios", "4.1-4.4")
