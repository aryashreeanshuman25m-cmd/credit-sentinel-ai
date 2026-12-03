"""Can I trust it? (Guideline Table 15, page 7; Tracker step 6.5)

Sources, indicator definitions and anchors, refresh log and model version.
The AI reliability log and model card are added at steps 5.8-5.9.
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup
from pipeline import config

setup("Methodology & Audit Trail")
header("Methodology & Audit Trail")
st.markdown(f"**Model version:** {config.weights()['model_version']}")
st.subheader("Indicators and anchors")
specs = config.indicator_specs()
st.dataframe(pd.DataFrame(specs).T.reset_index(names="code"), hide_index=True, use_container_width=True)
st.subheader("Back-test (summary basis, no look-ahead)")
bt = load_csv("data/processed/backtest_metrics.csv")
if bt is not None:
    st.dataframe(bt, hide_index=True, use_container_width=True)
st.subheader("AI reliability log")
rl = load_csv("data/processed/ai_reliability_log.csv")
if rl is not None:
    st.dataframe(rl, hide_index=True, use_container_width=True)
card = config.ROOT / "docs" / "model_card.md"
if card.exists():
    with st.expander("Model card"):
        st.markdown(card.read_text(encoding="utf-8"))
st.subheader("Refresh log")
log = load_csv("data/processed/refresh_log.csv")
if log is None:
    st.info("No refresh has run yet.")
else:
    st.dataframe(log.tail(50).iloc[::-1], hide_index=True, use_container_width=True)
footer()
