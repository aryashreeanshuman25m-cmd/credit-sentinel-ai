"""A5 insight and credit-memo agent (Tracker step 5.7; production prompt P16).

Planned: builds a facts JSON per company (CDPS, pillars, top drivers, red flags,
decision, covenants), calls the LLM with prompts/P16_credit_memo.md, passes the reply
through the reliability guard (A6) and stores the verified narrative in
data/processed/narratives.json. Without an API key it keeps the last verified narrative.
"""
from . import llm
from ._stage import pending


def run() -> dict:
    note = "LLM available" if llm.available() else "no API key: cached narrative will be used"
    return pending("narrative", "5.7", note)
