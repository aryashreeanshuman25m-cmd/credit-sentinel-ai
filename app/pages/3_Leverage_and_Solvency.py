"""Can the borrower service debt? (Guideline Table 15, page 4; Tracker step 6.3)

Planned: net debt / EBITDA, ICR, cash DSCR, Altman Z'', Ohlson O, Piotroski F;
debt maturity; rating history from the events register.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, setup

setup("Leverage & Solvency")
cid = header("Leverage & Solvency")
st.info("Built in Tracker step 6.3 once the distress models (step 4.6) are computed.")
footer()
