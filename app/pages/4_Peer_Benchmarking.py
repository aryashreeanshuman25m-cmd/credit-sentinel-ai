"""Is it company-specific? (Guideline Table 15, page 5; Tracker step 6.3)

Planned: CDPS ranking; pillar heatmap; CDPS vs 12-month return scatter; archetype labels.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup

setup("Peer Benchmarking")
cid = header("Peer Benchmarking")
cdps = load_csv("data/processed/cdps_latest.csv")
if cdps is None:
    st.info("Built in Tracker step 6.3; the ranking appears after the first scoring run.")
else:
    st.dataframe(cdps.sort_values("cdps"), hide_index=True, use_container_width=True)
footer()
