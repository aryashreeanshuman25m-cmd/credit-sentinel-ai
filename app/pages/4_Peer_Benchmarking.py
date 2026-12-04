"""Is it company-specific? Peer benchmarking (Guideline Table 15, page 5; Tracker steps 6.3 and 7.2)."""
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, no_scores, setup, show
from pipeline import peers

setup("Peer Benchmarking")
cid = header("Peer Benchmarking", "Is the borrower's risk company-specific or sector-wide?")
cdps = load_csv("data/processed/cdps_latest.csv")
ind = load_csv("data/processed/cdps_indicators.csv")
if cdps is None or ind is None:
    no_scores()
    footer()
    st.stop()
left, right = st.columns(2)
with left:
    show("ranking", cid)
with right:
    show("scatter", cid)
st.subheader("Risk archetypes and portfolio stance")
st.dataframe(peers.table(cdps), hide_index=True)
st.caption("Grow = exposure can increase; Grow selectively = Moderate and improving; Hold = Moderate; "
           "Contain = Elevated or High after trajectory. Archetype rules are in pipeline/peers.py.")
show("heatmap", cid)
st.subheader("What separates the peers")
st.dataframe(peers.differentiators(ind), hide_index=True)
st.caption("Indicators with the widest spread of risk scores across the five borrowers.")
med = cdps.median(numeric_only=True)
r = cdps.set_index("id").loc[cid]
sector = sum(cdps[f"pillar_{p}"].median() >= 55 for p in ["EQ", "CF", "LS", "FR", "MK"])
st.info(f"{cid} CDPS {r['cdps']:.0f} vs peer median {med['cdps']:.0f}. "
        + ("Several pillars are stretched across the whole peer set, so part of the risk is sector-wide."
           if sector >= 2 else "Peer medians are mostly below the stretch level, so the risk is largely company-specific."))
with st.expander("Indicator values by borrower"):
    t = ind.pivot(index="code", columns="id", values="value").round(3)
    t.insert(0, "indicator", ind.drop_duplicates("code").set_index("code")["name"])
    st.dataframe(t)
footer()
