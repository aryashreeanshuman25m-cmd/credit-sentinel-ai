"""What should I do? (Guideline Table 15, page 6; Tracker step 6.4)

Shows the decision matrix and covenant library now; from step 6.4 it adds the
borrower-specific decision, covenants with current value vs threshold, monitoring
triggers, a what-if simulator and the credit-memo download.
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import footer, header, setup
from pipeline import config

setup("Decision Desk")
cid = header("Decision Desk")
st.subheader("Decision matrix")
dm = config.weights()["decision_matrix"]
st.dataframe(pd.DataFrame(dm).T.reset_index(names="Band"), hide_index=True, use_container_width=True)
st.caption(config.weights()["pricing_disclaimer"])
st.subheader("Covenant library")
st.dataframe(pd.DataFrame(config.covenants()["covenants"]), hide_index=True, use_container_width=True)
footer()
