"""A1 extraction agent (Tracker step 5.1; prompts P06-P08).

Planned: pdfplumber reads annual-report and rating-rationale PDFs; the LLM fills a
JSON schema (auditor opinion, EoM, KAMs, CARO remarks, RPT balances, contingent
liabilities, corporate guarantees, contract assets, borrowing maturities; rating,
outlook, drivers, sensitivities). Every field carries a page reference and is checked
against a 30-field manual sample (target >= 95% field accuracy).
"""
from ._stage import pending


def run() -> dict:
    return pending("extract", "5.1")
