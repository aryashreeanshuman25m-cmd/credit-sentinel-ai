"""Can I trust it? Methodology and audit trail (Guideline Table 15, page 7; Tracker step 6.5).

Sources, how the CDPS is computed, indicator anchors, validation (back-test and calibration),
the AI reliability log, the model card, the data checks and the refresh log.
"""
import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import footer, freshness, header, load_csv, setup, show
from pipeline import config

setup("Methodology & Audit Trail")
cid = header("Methodology & Audit Trail", "Where do the numbers come from, how is the score built, and can it be trusted?")
w = config.weights()
tabs = st.tabs(["How the score works", "Sources", "Validation", "AI reliability", "Data checks", "Refresh log", "Model card"])

with tabs[0]:
    names = {p: b["name"] for p, b in config.anchors()["pillars"].items()}
    st.markdown(
        "**CDPS (0-100, higher = more risk)** = weighted pillar scores + convergence add-on, then floors.\n\n"
        "1. Each indicator is scored 0 (good anchor) to 100 (bad anchor), linearly between the anchors. "
        "Where peer blending applies: 70% absolute score + 30% peer percentile.\n"
        "2. A pillar score is the average of its available indicator scores. A pillar with under 60% of its "
        "indicators available is flagged low-confidence; a pillar with no data has its weight shared pro rata.\n"
        "3. Convergence add-on: +5 if three or four pillars are at 55 or more, +10 if all five are.\n"
        "4. Floors: knock-outs KO1-KO3 set a minimum of 76 (High); KO4-KO6 a minimum of 56 (Elevated); "
        "a Leverage & Solvency pillar of 65 or more sets a minimum of 56.\n"
        "5. Bands: Low <= 30, Moderate <= 55, Elevated <= 75, High above 75. A deteriorating trajectory "
        "(+5 points against about two quarters earlier) moves the action one band stricter.")
    st.dataframe(pd.DataFrame({"Pillar": [names[p] for p in w["pillar_weights"]],
                               "Weight": [f"{x:.0%}" for x in w["pillar_weights"].values()],
                               "Indicators": [", ".join(config.anchors()["pillars"][p]["indicators"]) for p in w["pillar_weights"]]}),
                 hide_index=True)
    specs = pd.DataFrame(config.indicator_specs()).T.reset_index(names="code")
    keep = [c for c in ["code", "pillar", "name", "good", "bad", "peer_blend", "freq"] if c in specs.columns]
    st.dataframe(specs[keep].astype(str), hide_index=True)

with tabs[1]:
    st.markdown(
        "| Data | Source | Refresh |\n|---|---|---|\n"
        "| Annual and quarterly financials (consolidated) | Screener.in exports; company annual reports and results filings | on results (refresh-results) |\n"
        "| Half-year balance sheet and cash flow | BSE/NSE results filings | on results |\n"
        "| Audit report, CARO, related parties, contingent liabilities | FY26 annual reports (AI extraction, module A1) | yearly |\n"
        "| Share prices, Nifty Infrastructure index | Yahoo Finance via yfinance | weekdays 16:30 IST |\n"
        "| Credit ratings | CRISIL, CARE, ICRA, India Ratings, Acuite press releases | weekly |\n"
        "| Promoter pledge | Shareholding pattern filings (BSE) | weekly |\n"
        "| Material events | Exchange filings and news (verified register) | weekly |\n")
    st.caption("Every raw file is listed with its URL and access date in the Source_Log sheet of the data workbook.")

with tabs[2]:
    left, right = st.columns(2)
    with left:
        show("auc", cid)
    with right:
        bt = load_csv("data/processed/backtest_metrics.csv")
        if bt is not None:
            st.dataframe(bt[["model", "hits", "events_scored", "median_lead_days", "false_alarms", "control_firm_years", "auc"]],
                         hide_index=True)
    st.caption("Six stress events (five defaults and DBL's 2022 downgrade), summary basis, data public at the time only. "
               "With six events each result moves 17 points per event: treat as illustrative.")
    cal = load_csv("data/processed/calibration_candidates.csv")
    if cal is not None:
        with st.expander("Calibration candidates (adopted only if AUC rises and false alarms do not)"):
            st.dataframe(cal, hide_index=True)
    sens = load_csv("data/processed/calibration_sensitivity.csv")
    if sens is not None:
        with st.expander("Weight sensitivity (±5 points per pillar)"):
            st.dataframe(sens, hide_index=True)

with tabs[3]:
    rl = load_csv("data/processed/ai_reliability_log.csv")
    if rl is not None:
        n = rl["result"].value_counts()
        c = st.columns(3)
        c[0].metric("Checks passed", int(n.get("pass", 0)))
        c[1].metric("For review", int(n.get("review", 0)))
        c[2].metric("Failed (output blocked)", int(n.get("fail", 0)))
        st.dataframe(rl, hide_index=True)
    g = load_csv("data/processed/a5_guard.csv")
    if g is not None:
        with st.expander("Credit-memo guard log (latest run)"):
            st.dataframe(g, hide_index=True)
    st.caption("Analyst sign-offs are recorded in data/raw/ai/signoff.csv.")

with tabs[4]:
    ck = load_csv("data/processed/checks_log.csv")
    if ck is not None:
        st.dataframe(ck["status"].value_counts().rename_axis("status").reset_index(name="checks"), hide_index=True)
        st.dataframe(ck[ck["status"] != "pass"], hide_index=True)

with tabs[5]:
    f = freshness()
    st.dataframe(pd.DataFrame(sorted(f.items()), columns=["item", "value"]), hide_index=True)
    log = load_csv("data/processed/refresh_log.csv")
    if log is None:
        st.info("No refresh has run yet.")
    else:
        st.dataframe(log.tail(60).iloc[::-1], hide_index=True)

with tabs[6]:
    card = config.ROOT / "docs" / "model_card.md"
    if card.exists():
        st.markdown(card.read_text(encoding="utf-8"))
footer()
