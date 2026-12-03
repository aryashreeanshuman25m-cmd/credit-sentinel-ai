"""Is profit turning into cash? (Guideline Table 15, page 3; Tracker step 6.3)

Planned: CFO vs EBITDA vs PAT; FCF; cash-conversion-cycle bridge; DSO (incl. contract
assets), DIO, DPO; change in NWC days.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, setup

setup("Cash Flow & Working Capital")
cid = header("Cash Flow & Working Capital")
st.info("Built in Tracker step 6.3 once the cash-flow analysis (step 4.3) is computed.")
footer()
