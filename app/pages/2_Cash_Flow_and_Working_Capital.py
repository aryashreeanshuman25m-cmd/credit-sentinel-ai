"""Is profit turning into cash? (Guideline Table 15, page 3; Tracker step 6.3)."""
import streamlit as st

import common  # noqa: F401
from common import fmt_num, footer, header, indicator_values, load_csv, setup, show

setup("Cash Flow & Working Capital")
cid = header("Cash Flow & Working Capital", "Does operating cash keep up with profit, and is working capital absorbing cash?")
v = indicator_values(cid)
h = load_csv("data/processed/panel_halfyear.csv")
h1 = h[(h["id"] == cid) & (h["period_type"] == "H1")] if h is not None else None
c = st.columns(6)
c[0].metric("CFO / EBITDA (3-yr avg)", fmt_num(v.get("CF1"), "%"), help="Good >= 80%; bad <= 20%")
c[1].metric("FCF margin", fmt_num(v.get("CF2"), "%"))
c[2].metric("Cash conversion cycle", fmt_num(v.get("CF3"), " days", 0), help="Includes contract assets (unbilled revenue)")
c[3].metric("Change in NWC days", fmt_num(v.get("CF4"), " days", 0))
c[4].metric("CFO volatility (CoV, 5 yrs)", fmt_num(v.get("CF5")))
c[5].metric("CFO, latest half year", f"Rs {h1['cfo'].iloc[-1]:,.0f} Cr" if h1 is not None and len(h1) and h1["cfo"].notna().iloc[-1]
            else "n/a", help="Unaudited half-year filing")

left, right = st.columns(2)
with left:
    show("cash", cid)
with right:
    show("wc", cid)
left, right = st.columns(2)
with left:
    show("halfyear", cid)
with right:
    st.subheader("Reading the numbers")
    st.markdown("- **CFO below PAT for several years** means profit is tied up in receivables or contract assets.\n"
                "- **Rising DSO including contract assets** is the typical EPC stress pattern: work is booked but not billed or paid.\n"
                "- **A negative half-year CFO** after a positive year often reflects seasonal billing, but a large swing "
                "needs the cash-flow bridge and receivable ageing.")
a = load_csv("data/processed/analysis_annual.csv")
if a is not None:
    with st.expander("Annual cash-flow and working-capital table"):
        cols = ["fy", "cfo", "ebitda", "pat", "cfo_ebitda", "cfo_pat", "capex_net", "fcf", "fcf_margin", "dso_incl_ca",
                "dio", "dpo", "ccc_incl_ca", "nwc_days", "delta_nwc_days"]
        t = a[(a["id"] == cid) & a["has_detail"]][[x for x in cols if x in a.columns]]
        st.dataframe(t.set_index("fy").round(2))
footer()
