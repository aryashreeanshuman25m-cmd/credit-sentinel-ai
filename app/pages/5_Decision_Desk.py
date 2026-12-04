"""What should I do? The Decision Desk (Guideline Table 15, page 6; Tracker steps 6.4 and 7.1).

Recommended stance from the decision matrix, covenant tests against current values, monitoring
triggers, a what-if simulator that re-scores the borrower with model v1.0, and the credit memo.
"""
import json

import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import BAND_COLOURS, chip, footer, header, indicator_values, latest, load_json, no_scores, setup
from pipeline import config, decision

setup("Decision Desk")
cid = header("Decision Desk", "What should the lender do, on what terms, and what would change the call?")
row = latest(cid)
if row is None:
    no_scores()
    footer()
    st.stop()

st.markdown(f"### {chip(row['action'], BAND_COLOURS.get(row['applied_band'], '#1F3864'))}", unsafe_allow_html=True)
c = st.columns(4)
c[0].metric("CDPS and band", f"{row['cdps']:.0f} · {row['band']}")
c[1].metric("Band applied (after trajectory)", row["applied_band"], help="A deteriorating trajectory moves the action one band stricter")
c[2].metric("Pricing guidance", row["pricing"])
c[3].metric("Monitoring", row["monitoring"])
st.markdown(f"**Limit stance:** {row['limit_stance']} · **Covenant set:** {row['covenant_set']}")
ov = decision.override(cid)
if ov:
    st.warning(f"**Analyst override ({ov['status']}, {ov['date']}):** {ov['override_action']}  \n"
               f"Why: {ov['reason']}  \nConditions to lift: {ov['conditions_to_lift']}  \nBy: {ov['analyst']}")
st.caption(config.weights()["pricing_disclaimer"])

tab1, tab2, tab3, tab4 = st.tabs(["Covenants and triggers", "What-if simulator", "Credit memo", "Decision matrix"])

with tab1:
    st.subheader("Covenant tests against current values")
    ct = decision.covenant_tests(cid)
    st.dataframe(ct, hide_index=True,
                 column_config={"proposed": st.column_config.CheckboxColumn("proposed for this borrower")})
    st.caption("Thresholds are illustrative (config/covenants.yaml). 'Proposed' marks covenants linked to this "
               "borrower's top CDPS drivers.")
    st.subheader("Monitoring triggers (always on)")
    st.dataframe(decision.monitoring_status(cid), hide_index=True)

with tab2:
    st.subheader("What would change the call?")
    st.caption("Move the sliders to test a scenario. Peers, knock-outs, weights and anchors stay fixed (model v1.0).")
    v = indicator_values(cid)
    sliders = [("LS1", "Net debt / EBITDA (x)", 0.0, 10.0, 0.1), ("LS2", "Interest cover EBIT / interest (x)", 0.0, 10.0, 0.1),
               ("CF1", "CFO / EBITDA, 3-yr average", -0.5, 1.5, 0.05), ("CF3", "Cash conversion cycle (days)", 0.0, 400.0, 5.0),
               ("EQ4", "Non-operating share of PBT", 0.0, 1.0, 0.05), ("MK3", "Promoter pledge (% of promoter shares)", 0.0, 1.0, 0.05)]
    overrides = {}
    cols = st.columns(3)
    for i, (code, label, lo, hi, step) in enumerate(sliders):
        cur = v.get(code)
        if cur is None:
            cols[i % 3].caption(f"{label}: no current value")
            continue
        start = float(min(max(cur, lo), hi))
        new = cols[i % 3].slider(f"{label} · now {cur:.2f}", min_value=lo, max_value=hi, value=round(start / step) * step,
                                 step=step, key=f"wi_{cid}_{code}")
        if abs(new - start) > step / 2:
            overrides[code] = new
    res = decision.what_if(cid, overrides)
    r1, r2, r3 = st.columns(3)
    r1.metric("Scenario CDPS", f"{res['cdps']:.1f}", delta=f"{res['cdps'] - row['cdps']:+.1f} pts", delta_color="inverse")
    r2.metric("Scenario band", res["band"], help=f"trajectory {res['trajectory']}, applied band {res['applied_band']}")
    r3.metric("Scenario action", res["action"])
    if overrides:
        st.caption("Changed: " + ", ".join(f"{k} -> {x:.2f}" for k, x in overrides.items()))
    if res["floor"]:
        st.caption(f"A floor of {res['floor']} applies (knock-out or solvency floor), so improvements below it do not lower the score.")

with tab3:
    nar = load_json("data/processed/narratives.json").get(cid, {})
    st.markdown(f"**Credit-memo summary** · source: {nar.get('status', 'n/a')}")
    st.write(nar.get("memo", "No memo yet."))
    for i in nar.get("covenants", []):
        st.markdown(f"- **{i.get('id', '')}** · {i.get('rationale', '')}")
    d1, d2 = st.columns(2)
    try:
        d1.download_button("Download credit memo (Word)", decision.memo_docx(cid), file_name=f"credit_memo_{cid}.docx",
                           mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    except Exception as exc:  # noqa: BLE001 - the JSON download still works
        d1.caption(f"Word memo unavailable ({type(exc).__name__}).")
    d2.download_button("Download memo data (JSON)", json.dumps(nar, indent=2, ensure_ascii=False),
                       file_name=f"credit_memo_{cid}.json", mime="application/json")

with tab4:
    dm = pd.DataFrame(config.weights()["decision_matrix"]).T.reset_index(names="Band")
    dm.insert(1, "this borrower", dm["Band"].eq(row["applied_band"]).map({True: "◀ applied", False: ""}))
    st.dataframe(dm, hide_index=True)
    st.subheader("Covenant library")
    st.dataframe(pd.DataFrame(config.covenants()["covenants"]), hide_index=True)
footer()
