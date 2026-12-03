"""A2 text red-flag NLP (Tracker step 5.2; prompt P12).

Planned: sentence-level classification of rating rationales, auditor reports and
announcements into the red-flag taxonomy (liquidity, receivables, claims/arbitration,
related parties, governance/regulatory, execution) with severity and tone; a finance
lexicon cross-check flags disagreements for manual review. Feeds MK5 and FR7.
"""
from ._stage import pending


def run() -> dict:
    return pending("textflags", "5.2")
