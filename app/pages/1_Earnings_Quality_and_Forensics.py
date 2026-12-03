"""Is profit real? (Guideline Table 15, page 2; Tracker step 6.3)

Interim view from Phase 4 (steps 4.4-4.8): Beneish M-score and components, Dechow F, Montier C, Benford
first-digit test, PBT bridge (core operating vs other income vs exceptional) and rule-based flags.
The full page design (heat tables, thresholds, anomaly timeline) is built in step 6.3.
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup

setup("Earnings Quality & Forensics")
cid = header("Earnings Quality & Forensics")
m = load_csv("data/processed/models_annual.csv")
b = load_csv("data/processed/profit_bridge.csv")
bf = load_csv("data/processed/benford_summary.csv")
fl = load_csv("data/processed/analysis_flags.csv")
if m is None:
    st.info("Model outputs appear after the results pipeline runs (Tracker steps 4.4-4.7).")
else:
    st.caption("Interim Phase 4 view · forensic indicators are signals for investigation, not findings of misstatement.")
    mc = m[m["id"] == cid].set_index("fy")
    last = mc.dropna(subset=["benD_M"]).iloc[-1]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Beneish M ({last.name})", f"{last['benD_M']:.2f}", help="> -1.78 likely manipulator; > -2.22 watch")
    c1.caption(last["benD_M_zone"])
    dec = mc.dropna(subset=["dec_F"])
    if len(dec):
        c2.metric(f"Dechow F ({dec.index[-1]})", f"{dec['dec_F'].iloc[-1]:.2f}", help="> 1 above normal; > 2.45 high")
        c2.caption(dec["dec_F_zone"].iloc[-1])
    mon = mc.dropna(subset=["mon_C"])
    if len(mon):
        c3.metric(f"Montier C ({mon.index[-1]})", f"{mon['mon_C'].iloc[-1]:.0f} / 6", help="4 or more = strong warning")
    if bf is not None:
        r = bf[(bf["id"] == cid) & bf["scope"].str.startswith("pooled")].iloc[0]
        c4.metric("Benford MAD (pooled)", f"{r['mad']:.4f}", help="Expected MAD for this sample size shown below")
        c4.caption(f"expected {r['mad_expected']:.4f} · simulated p = {r['p_sim']:.2f}")
    st.subheader("Beneish M-score: detail (D) and summary (S) bases")
    st.line_chart(mc[["benD_M", "benS_M"]].rename(columns={"benD_M": "M (detail)", "benS_M": "M (summary)"}))
    comp = ["benD_DSRI", "benD_GMI", "benD_AQI", "benD_SGI", "benD_DEPI", "benD_SGAI", "benD_TATA", "benD_LVGI", "benD_M"]
    st.dataframe(mc[comp].dropna(how="all").rename(columns=lambda c: c.replace("benD_", "")).round(2),
                 use_container_width=True)
    if b is not None:
        st.subheader("Where does profit before tax come from? (Rs crore)")
        bb = b[b["id"] == cid].set_index("fy")[["core_operating_pbt", "other_income_ordinary", "exceptional_items", "pbt"]]
        st.bar_chart(bb.drop(columns="pbt"))
        st.dataframe(bb.round(1), use_container_width=True)
    if bf is not None:
        st.subheader("Benford first-digit distribution (pooled FY22-FY26)")
        r = bf[(bf["id"] == cid) & bf["scope"].str.startswith("pooled")].iloc[0]
        import numpy as np
        dig = pd.DataFrame({"actual": [r[f"p{d}"] for d in range(1, 10)],
                            "Benford": np.log10(1 + 1 / np.arange(1, 10))}, index=[str(d) for d in range(1, 10)])
        st.bar_chart(dig)
    if fl is not None:
        st.subheader("Rule-based flags")
        st.dataframe(fl[fl["id"] == cid].sort_values("fy", ascending=False), hide_index=True, use_container_width=True)
footer()
