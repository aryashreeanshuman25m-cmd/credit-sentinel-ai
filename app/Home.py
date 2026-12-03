"""Credit Cockpit — landing page (Guideline §7.2; Tracker step 6.2).

Answers the brief's five questions: what am I looking at, how is the borrower doing,
where are the risks / opportunities, what to investigate, what decision to consider.
Until the first full pipeline run produces data/processed/cdps_latest.csv, the page
shows the universe, the CDPS design and the verified events register.
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401  (sets sys.path)
from common import BAND_COLOURS, footer, header, load_csv, setup
from pipeline import config

setup("Credit Cockpit")
cid = header("Credit Cockpit")
company = next(c for c in config.universe()["companies"] if c["id"] == cid)
st.markdown(f"**{company['name']}** · {company['segment']} · consolidated · peers: "
            f"{', '.join(c['id'] for c in config.universe()['companies'] if c['id'] != cid)}")

cdps = load_csv("data/processed/cdps_latest.csv")
if cdps is not None and cid in set(cdps["id"]):
    row = cdps.set_index("id").loc[cid]
    rank = int(cdps["cdps"].rank(method="min").loc[cdps["id"] == cid].iloc[0])
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("CDPS (0-100)", f"{row['cdps']:.0f}", help="Credit Deterioration Probability Score")
    c1.markdown(f"<span style='background:{BAND_COLOURS[row['band']]};color:white;padding:2px 10px;"
                f"border-radius:10px'>{row['band'].upper()}</span>", unsafe_allow_html=True)
    c2.metric("Trajectory", row["trajectory"])
    c3.metric("Recommended action", row["action"])
    c4.metric("Peer rank (1 = lowest risk)", f"{rank} / {len(cdps)}")
    c5.metric("Knock-outs", row["knock_outs"] if isinstance(row["knock_outs"], str) and row["knock_outs"] else "None")
    pillars = {p: row.get(f"pillar_{p}") for p in config.weights()["pillar_weights"]}
    left, right = st.columns([2, 3])
    with left:
        st.subheader("CDPS by pillar")
        st.bar_chart(pd.Series(pillars, name="risk points"))
        st.caption(f"Previous {row['previous_cdps']:.0f} ({row['trajectory_basis']}) · model v{row['model_version']}")
    with right:
        st.subheader("AI insights (verified)")
        nar = config.PROCESSED_DIR / "narratives.json"
        if nar.exists():
            import json

            n = json.loads(nar.read_text(encoding="utf-8")).get(cid, {})
            st.caption(f"Source: {n.get('status', 'n/a')} · every number checked against the facts file")
            for i in n.get("insights", []):
                st.markdown(f"- **{i.get('pillar', '')}** · {i.get('text', '')}")
    drv = load_csv("data/processed/cdps_indicators.csv")
    if drv is not None:
        st.subheader("Top drivers and what to investigate next")
        d = drv[drv["id"] == cid].sort_values("contribution", ascending=False).head(5)
        st.dataframe(d[["code", "name", "value", "score", "contribution", "period"]], hide_index=True,
                     use_container_width=True)
else:
    st.info("Scores appear here after the first full pipeline run (Phases 2-5). "
            "The design below is what the cockpit will compute.")
    st.subheader("CDPS design")
    w = config.weights()["pillar_weights"]
    names = {p: b["name"] for p, b in config.anchors()["pillars"].items()}
    st.dataframe(pd.DataFrame({"Pillar": [names[p] for p in w], "Weight": [f"{v:.0%}" for v in w.values()],
                               "Indicators": [len(config.anchors()["pillars"][p]["indicators"]) for p in w]}),
                 hide_index=True, use_container_width=True)

st.subheader("Material events register")
ev = load_csv("data/events.csv")
if ev is not None:
    sel = ev[ev["id"] == cid].sort_values("date", ascending=False)
    st.dataframe(sel[["date", "type", "description", "source", "verified"]], hide_index=True, use_container_width=True)

footer()
