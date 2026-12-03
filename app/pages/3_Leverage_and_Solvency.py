"""Can the borrower service debt? (Guideline Table 15, page 4; Tracker step 6.3)

Interim view from Phase 4 (steps 4.2 and 4.6): net debt / EBITDA, interest cover, cash DSCR, Altman Z'',
Ohlson O-score probability and Piotroski F-score on both bases. Full design in step 6.3.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup

setup("Leverage & Solvency")
cid = header("Leverage & Solvency")
a = load_csv("data/processed/analysis_annual.csv")
m = load_csv("data/processed/models_annual.csv")
if a is None or m is None:
    st.info("Solvency analysis appears after the results pipeline runs (Tracker steps 4.2 and 4.6).")
else:
    st.caption("Interim Phase 4 view · one model alone is not a verdict: compare the three distress models")
    s = a[a["id"] == cid].set_index("fy")
    mm = m[m["id"] == cid].set_index("fy")
    last, lm = s.iloc[-1], mm.iloc[-1]
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Net debt / EBITDA", f"{last['nd_ebitda']:.2f}x")
    c2.metric("EBIT / finance cost", f"{last['icr_ebit']:.2f}x")
    c3.metric("Altman Z''", f"{lm['altD_Z']:.2f}", help="> 2.60 safe; 1.10-2.60 grey; < 1.10 distress")
    c3.caption(lm["altD_Z_zone"])
    c4.metric("Ohlson P(distress)", f"{lm['ohlD_P']:.0%}")
    c5.metric("Piotroski F", f"{lm['pioD_F']:.0f} / 9")
    st.subheader("Distress models over time")
    st.line_chart(mm[["altD_Z", "altS_Z"]].rename(columns={"altD_Z": "Z'' detail", "altS_Z": "Z'' summary"}))
    st.line_chart(mm[["ohlD_P", "ohlS_P"]].rename(columns={"ohlD_P": "Ohlson P detail", "ohlS_P": "Ohlson P summary"}))
    cols = ["current_ratio", "debt_equity", "nd_ebitda", "icr_ebitda", "icr_ebit", "cash_dscr", "roce", "roe"]
    st.dataframe(s[cols].round(2), use_container_width=True)
footer()
