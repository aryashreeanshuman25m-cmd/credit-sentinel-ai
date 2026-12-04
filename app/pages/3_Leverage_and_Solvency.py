"""Can the borrower service its debt? (Guideline Table 15, page 4; Tracker step 6.3)."""
import streamlit as st

import common  # noqa: F401
from common import fmt_num, footer, header, indicator_values, load_csv, setup, show

setup("Leverage & Solvency")
cid = header("Leverage & Solvency", "Can the borrower service its debt, and is leverage moving the wrong way?")
v = indicator_values(cid)
c = st.columns(6)
c[0].metric("Net debt / EBITDA (TTM)", fmt_num(v.get("LS1"), "x"), help="Covenant reference <= 3.0x")
c[1].metric("Interest cover (EBIT, TTM)", fmt_num(v.get("LS2"), "x"), help="Covenant reference >= 3.0x")
c[2].metric("Cash DSCR", fmt_num(v.get("LS3"), "x"), help="Covenant reference >= 1.3x")
c[3].metric("Altman Z''", fmt_num(v.get("LS4")), help="Below 1.1 distress; above 2.6 safe")
c[4].metric("Ohlson O probability", fmt_num(v.get("LS5"), "%"), help="Above 50% = distress signal")
c[5].metric("Piotroski F", fmt_num(v.get("LS6"), digits=0) + " / 9" if "LS6" in v else "n/a")
show("leverage", cid)
show("distress", cid)
left, right = st.columns(2)
with left:
    st.subheader("Rating history")
    rh = load_csv("data/raw/ratings_history.csv")
    if rh is not None:
        st.dataframe(rh[rh["id"] == cid].sort_values("date", ascending=False)[
            ["date", "agency", "instrument", "rating", "outlook_watch", "action"]], hide_index=True)
with right:
    st.subheader("Debt and net worth (Rs crore)")
    p = load_csv("data/processed/panel_annual.csv")
    if p is not None:
        t = p[(p["id"] == cid) & p["has_detail"]][["fy", "total_debt_incl_leases", "net_debt", "net_worth", "ebitda"]]
        t = t.assign(debt_to_equity=(t["total_debt_incl_leases"] / t["net_worth"]).round(2))
        st.dataframe(t.set_index("fy").round(0))
pl = load_csv("data/raw/pledge.csv")
if pl is not None:
    with st.expander("Promoter pledge history"):
        st.dataframe(pl[pl["id"] == cid], hide_index=True)
footer()
