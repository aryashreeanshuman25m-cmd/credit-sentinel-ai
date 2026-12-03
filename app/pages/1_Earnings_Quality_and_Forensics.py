"""Is profit real? (Guideline Table 15, page 2; Tracker step 6.3)

Planned: Beneish M-score component heat table vs thresholds; accruals and CFO/PAT trend;
non-operating share of PBT; Benford first-digit chart; Montier C-score and Dechow F-score;
anomaly timeline from A3.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, setup

setup("Earnings Quality & Forensics")
cid = header("Earnings Quality & Forensics")
st.info("Built in Tracker step 6.3 once the forensic models (steps 4.4-4.7) are computed.")
footer()
