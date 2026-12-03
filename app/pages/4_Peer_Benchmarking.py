"""Is it company-specific? (Guideline Table 15, page 5; Tracker step 6.3)

Until the CDPS engine runs (step 5.4) the page shows the Phase 4 indicator snapshot: FY26 value and absolute
anchor score (0 = good anchor, 100 = bad anchor) for every indicator built so far, across the five companies.
"""
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup
from pipeline import config

setup("Peer Benchmarking")
cid = header("Peer Benchmarking")
cdps = load_csv("data/processed/cdps_latest.csv")
snap = load_csv("data/processed/indicators_phase4.csv")
if cdps is not None:
    st.dataframe(cdps.sort_values("cdps"), hide_index=True, use_container_width=True)
if snap is not None:
    names = {k: v["name"] for k, v in config.indicator_specs().items()}
    st.subheader("Phase 4 indicator snapshot (FY26)")
    st.caption("Absolute anchor score before peer blend, coverage rules, convergence add-on and knock-outs (step 5.4).")
    sc = snap.pivot(index="code", columns="id", values="abs_score").round(0)
    sc.insert(0, "indicator", sc.index.map(names))
    st.dataframe(sc, use_container_width=True)
    st.subheader("Underlying values")
    st.dataframe(snap.pivot(index="code", columns="id", values="value").round(3), use_container_width=True)
elif cdps is None:
    st.info("Built in Tracker step 6.3; the ranking appears after the first scoring run.")
footer()
