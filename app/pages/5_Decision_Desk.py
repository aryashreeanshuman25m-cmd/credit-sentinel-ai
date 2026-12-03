"""What should I do? (Guideline Table 15, page 6; Tracker step 6.4)

Shows the decision matrix and covenant library now; from step 6.4 it adds the
borrower-specific decision, covenants with current value vs threshold, monitoring
triggers, a what-if simulator and the credit-memo download.
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import footer, header, load_csv, setup
from pipeline import config

setup("Decision Desk")
cid = header("Decision Desk")
cdps = load_csv("data/processed/cdps_latest.csv")
if cdps is not None and cid in set(cdps["id"]):
    r = cdps.set_index("id").loc[cid]
    st.subheader(f"Recommended stance: {r['action']}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Band applied (after trajectory)", r["applied_band"])
    c2.metric("Pricing guidance", r["pricing"])
    c3.metric("Monitoring", r["monitoring"])
    st.markdown(f"**Limit stance:** {r['limit_stance']} · **Covenants proposed:** {r['covenants']}")
    nar = config.PROCESSED_DIR / "narratives.json"
    if nar.exists():
        import json

        n = json.loads(nar.read_text(encoding="utf-8")).get(cid, {})
        st.markdown("**Credit-memo summary** (" + n.get("status", "") + ")")
        st.write(n.get("memo", ""))
        st.download_button("Download memo (JSON)", json.dumps(n, indent=2, ensure_ascii=False),
                           file_name=f"credit_memo_{cid}.json")
st.subheader("Decision matrix")
dm = config.weights()["decision_matrix"]
st.dataframe(pd.DataFrame(dm).T.reset_index(names="Band"), hide_index=True, use_container_width=True)
st.caption(config.weights()["pricing_disclaimer"])
st.subheader("Covenant library")
st.dataframe(pd.DataFrame(config.covenants()["covenants"]), hide_index=True, use_container_width=True)
footer()
