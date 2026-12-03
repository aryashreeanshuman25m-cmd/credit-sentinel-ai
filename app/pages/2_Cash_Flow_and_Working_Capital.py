"""Is profit turning into cash? (Guideline Table 15, page 3; Tracker step 6.3)

Interim view from Phase 4 (step 4.3): CFO vs EBITDA vs PAT, FCF, working-capital cycle (DSO incl. contract
assets, DIO, DPO, CCC), change in NWC days and CFO volatility. Full design in step 6.3.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup

setup("Cash Flow & Working Capital")
cid = header("Cash Flow & Working Capital")
a = load_csv("data/processed/analysis_annual.csv")
if a is None:
    st.info("Cash-flow analysis appears after the results pipeline runs (Tracker step 4.3).")
else:
    st.caption("Interim Phase 4 view · Rs crore · FY = year ending 31 March")
    s = a[a["id"] == cid].set_index("fy")
    last = s.iloc[-1]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("CFO / PAT (3-yr)", f"{last['cfo_pat_3y']:.2f}x")
    c2.metric("CFO / EBITDA (3-yr)", f"{last['cfo_ebitda_3y']:.2f}x")
    c3.metric("FCF margin", f"{last['fcf_margin']:.1%}" if last["fcf_margin"] == last["fcf_margin"] else "n/a")
    c4.metric("CCC incl. contract assets", f"{last['ccc_incl_ca']:.0f} days")
    st.subheader("Profit vs cash")
    st.line_chart(s[["ebitda", "pat", "cfo"]].rename(columns=str.upper))
    st.subheader("Working-capital cycle (days, revenue basis)")
    st.line_chart(s[["dso_incl_ca", "dio", "dpo", "ccc_incl_ca"]].dropna(how="all"))
    cols = ["cfo", "capex_net", "fcf", "fcf_margin", "tax_paid", "wc_change_cf", "bridge_other", "delta_nwc_days", "cfo_cov_5y"]
    st.dataframe(s[cols].dropna(how="all").round(2), use_container_width=True)
footer()
