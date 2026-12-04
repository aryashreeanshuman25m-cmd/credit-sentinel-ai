"""Is profit real? Earnings quality and forensic signals (Guideline Table 15, page 2; Tracker step 6.3)."""
import pandas as pd
import streamlit as st

import common  # noqa: F401
from common import fmt_num, footer, header, indicator_values, load_csv, setup, show

setup("Earnings Quality & Forensics")
cid = header("Earnings Quality & Forensics", "Is reported profit real and backed by cash, and do forensic tests flag anything?")
st.caption("Forensic indicators are signals that warrant investigation, not findings of misstatement.")
v = indicator_values(cid)
m = load_csv("data/processed/models_annual.csv")
mc = m[m["id"] == cid].set_index("fy") if m is not None else pd.DataFrame()

c = st.columns(6)
c[0].metric("Beneish M (FY26)", fmt_num(v.get("EQ3")), help="Above -2.22 watch; above -1.78 likely manipulator")
c[1].metric("Dechow F", fmt_num(v.get("FR3")), help="Above 1 = above-normal risk; above 2.45 high")
c[2].metric("Montier C", fmt_num(v.get("FR2"), digits=0) + " / 6" if "FR2" in v else "n/a", help="4 or more = strong warning")
c[3].metric("Non-operating share of PBT", fmt_num(v.get("EQ4"), "%"), help="Other income plus exceptional items")
c[4].metric("CFO / PAT (3 years)", fmt_num(v.get("EQ1"), "x"), help="Below 0.3x = profit not converting to cash")
c[5].metric("AI anomaly percentile", fmt_num(v.get("FR8"), "%"), help="Isolation Forest, latest quarter (risk-oriented)")

left, right = st.columns(2)
with left:
    show("bridge", cid)
with right:
    show("mscore", cid)

left, right = st.columns(2)
with left:
    show("benford", cid)
    st.caption("Benford is a weak signal on small samples; it carries a low weight in the score.")
with right:
    st.subheader("AI anomaly detector (latest quarter)")
    an = load_csv("data/processed/anomaly_latest.csv")
    if an is not None and cid in set(an["id"]):
        r = an.set_index("id").loc[cid]
        st.markdown(f"Quarter to **{r['period']}** sits at the **{r['FR8_value']:.0%}** risk percentile of the "
                    "five-company, multi-quarter panel.")
        if isinstance(r["top_contributors"], str):
            st.markdown("Ratios pushing it out of line: " + r["top_contributors"])
        else:
            st.caption("No ratio is unusually risky in this quarter.")
    st.subheader("Audit and disclosure (FY26)")
    d = load_csv("data/processed/disclosure_flags.csv")
    if d is not None and cid in set(d["id"]):
        r = d.set_index("id").loc[cid]
        st.markdown(f"- Auditor: **{r['auditor']}** · opinion **{r['opinion']}** · emphasis of matter: {r['emphasis_of_matter']}\n"
                    f"- Key audit matters: {r['kam']}\n"
                    f"- Audit-trail exception: {r['audit_trail_exception']} · signal {r['FR7_audit_signal']:.0f}/100 ({r['FR7_reason']})\n"
                    f"- Related-party exposure Rs {r['rpt_exposure_cr']:,.0f} Cr ({r['FR5_rpt_intensity']:.0%} of net worth) · "
                    f"contingent liabilities {r['FR6_contingent_to_nw']:.0%} of net worth")
        st.caption(f"Fields human-verified: {r['fields_human_verified']:.0f} of {r['fields_total']:.0f}")

st.subheader("Red flags in rating reports and filings (AI text classifier)")
tf = load_csv("data/processed/text_flags.csv")
if tf is not None:
    t = tf[(tf["id"] == cid)]
    if t.empty:
        st.caption("No classified statements for this borrower.")
    else:
        t = t.assign(category=t["llm_cat"].fillna(t["cat_lex"]), polarity=t["llm_pol"].fillna(t["pol_lex"]))
        st.dataframe(t.sort_values(["red_flag", "date"], ascending=[False, False])[
            ["date", "statement", "category", "polarity", "red_flag", "review_reason", "human_verified"]], hide_index=True)

with st.expander("Beneish components and rule-based flags"):
    comp = ["benD_DSRI", "benD_GMI", "benD_AQI", "benD_SGI", "benD_DEPI", "benD_SGAI", "benD_TATA", "benD_LVGI", "benD_M"]
    if len(mc):
        st.dataframe(mc[comp].dropna(how="all").rename(columns=lambda x: x.replace("benD_", "")).round(2))
    fl = load_csv("data/processed/analysis_flags.csv")
    if fl is not None:
        st.dataframe(fl[fl["id"] == cid].sort_values("fy", ascending=False), hide_index=True)
footer()
