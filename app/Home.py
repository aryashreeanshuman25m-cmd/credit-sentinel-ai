"""Credit Cockpit, the landing page (Guideline §7.2; Tracker step 6.2).

Answers the brief's five questions within ten seconds, top to bottom:
  1 What am I looking at?          borrower, model, data freshness (header)
  2 How is the borrower doing?     verdict line, CDPS gauge, band, trajectory, peer rank
  3 Where are the risks?           pillar bars, top drivers, verified AI insights, alerts
  4 What should I investigate?     "investigate next" list with the evidence to request
  5 What decision to consider?     action chip, limit stance, pricing (Decision Desk has the detail)
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401  (sets sys.path)
from common import BAND_COLOURS, chip, footer, header, kos_text, latest, load_csv, load_json, no_scores, setup, show
from pipeline import config, decision

setup("Credit Cockpit")
cid = header("Credit Cockpit", "Is this EPC borrower's credit deteriorating, why, and what should the lender do?")
company = next(c for c in config.universe()["companies"] if c["id"] == cid)
peers = [c["id"] for c in config.universe()["companies"] if c["id"] != cid]
st.markdown(f"**{company['name']}** · {company['segment']} · consolidated financials · peers: {', '.join(peers)}")

row = latest(cid)
if row is None:
    no_scores()
    footer()
    st.stop()

cdps = load_csv("data/processed/cdps_latest.csv")
ind = load_csv("data/processed/cdps_indicators.csv")
nar = load_json("data/processed/narratives.json").get(cid, {})
rank = int(cdps["cdps"].rank(method="min").loc[cdps["id"] == cid].iloc[0])
drv = ind[ind["id"] == cid].sort_values("contribution", ascending=False) if ind is not None else pd.DataFrame()
main = drv.iloc[0] if len(drv) else None
prev = row["previous_cdps"]

# ---- verdict line (the ten-second answer)
risk_txt = f"main risk: {main['name']} ({main['value']:.3g})" if main is not None and pd.notna(main["value"]) else ""
provisional = " (provisional: compared with the FY25 annual score)" if "annual" in str(row["trajectory_basis"]) else ""
st.markdown(
    f"<div class='verdict'><b>{cid}: {row['band']} risk, CDPS {row['cdps']:.0f}/100, {row['trajectory'].lower()}</b>"
    f" (was {prev:.0f}{provisional}) · {risk_txt} · <b>Action: {row['action']}</b></div>", unsafe_allow_html=True)

ov = decision.override(cid)
if ov:
    st.warning(f"Analyst override ({ov['status']}): **{ov['override_action']}**. See the Decision Desk for the reason.")

# ---- status strip
c1, c2, c3, c4 = st.columns([1.3, 1, 1.2, 1])
with c1:
    show("gauge", cid)
with c2:
    st.metric("Trajectory (vs about 2 quarters back)", row["trajectory"],
              delta=f"{row['cdps'] - prev:+.1f} pts" if pd.notna(prev) else None, delta_color="inverse",
              help=str(row["trajectory_basis"]))
    st.metric("Peer rank (1 = lowest risk)", f"{rank} of {len(cdps)}")
with c3:
    st.markdown("**Recommended action**")
    st.markdown(chip(row["action"], BAND_COLOURS.get(row["applied_band"], "#1F3864")), unsafe_allow_html=True)
    st.caption(f"Band applied after trajectory: **{row['applied_band']}** · limit: {row['limit_stance']} · "
               f"pricing: {row['pricing']}")
with c4:
    st.metric("Knock-outs active", kos_text(row))
    al = load_csv("data/processed/alerts.csv")
    mine = al[al["id"] == cid] if al is not None and len(al) else pd.DataFrame()
    st.metric("Alerts on record", len(mine), help="Band change, CDPS move of 5+ points, or a new knock-out")

st.divider()
left, right = st.columns([1, 1])
with left:
    st.subheader("Where the risk sits")
    show("pillars", cid)
    low = str(row.get("low_confidence_pillars", ""))
    if low and low != "nan":
        st.caption(f"Low data coverage: {low}")
with right:
    st.subheader("AI insights (verified)")
    st.caption(f"Source: {nar.get('status', 'n/a')} · every number is checked against the facts file before display")
    for i in nar.get("insights", []):
        sev = {"high": "🔴", "medium": "🟠", "low": "🟢"}.get(i.get("severity", ""), "•")
        st.markdown(f"{sev} **{i.get('pillar', '')}** · {i.get('text', '')}")
    if not nar.get("insights"):
        st.caption("No verified narrative yet.")

st.subheader("CDPS trend and events")
show("trend", cid)

left, right = st.columns([1, 1])
with left:
    st.subheader("Top red flags")
    show("drivers", cid)
with right:
    st.subheader("Investigate next")
    items = nar.get("investigate", [])
    if items:
        for n, i in enumerate(items, 1):
            st.markdown(f"**{n}. {i.get('item', '')}**  \n{i.get('evidence_to_request', '')}")
    else:
        st.caption("Nothing flagged for investigation.")
    st.caption("Full decision, covenant tests and the what-if simulator are on the Decision Desk page.")

st.subheader("Alerts")
if al is None or al.empty:
    st.caption("No alerts yet. Alerts are raised when a band changes, CDPS moves 5+ points or a knock-out activates.")
else:
    tab1, tab2 = st.tabs([f"{cid}", "All borrowers"])
    with tab1:
        if mine.empty:
            st.caption("No alerts for this borrower.")
        else:
            st.dataframe(mine.sort_values("date", ascending=False), hide_index=True)
    with tab2:
        st.dataframe(al.sort_values("date", ascending=False).head(50), hide_index=True)

with st.expander("Material events register"):
    ev = load_csv("data/events.csv")
    if ev is not None:
        sel = ev[ev["id"] == cid].sort_values("date", ascending=False)
        st.dataframe(sel[["date", "type", "description", "source", "verified"]], hide_index=True)

footer()
