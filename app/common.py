"""Shared helpers for the Streamlit pages: data loading, freshness badge, styling."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline import config  # noqa: E402

BAND_COLOURS = {b["name"]: b["colour"] for b in config.weights()["bands"]}
DISCLAIMER = ("Credit Sentinel AI is an academic decision-support prototype built on public data. "
              "Forensic indicators are signals that warrant investigation, not findings of wrongdoing. "
              "Pricing and covenant outputs are illustrative.")


def setup(title: str) -> None:
    st.set_page_config(page_title=f"Credit Sentinel AI · {title}", page_icon="🛡️", layout="wide")


@st.cache_data(ttl=600)
def load_csv(rel: str) -> pd.DataFrame | None:
    p = ROOT / rel
    if not p.exists():
        return None
    try:
        return pd.read_csv(p)
    except pd.errors.ParserError:      # e.g. an old ragged log: show what can be read
        return pd.read_csv(p, engine="python", on_bad_lines="skip")


@st.cache_data(ttl=600)
def freshness() -> dict:
    p = config.PROCESSED_DIR / "freshness.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _age_days(ts: str | None) -> float | None:
    if not ts:
        return None
    t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - t).total_seconds() / 86400


def freshness_badge() -> None:
    f = freshness()
    age = _age_days(f.get("market_ok"))
    thr = config.refresh()["staleness"]
    if age is None:
        st.caption("⚪ No scheduled refresh has run yet")
        return
    colour = "🟢" if age <= thr["market_days_green"] else ("🟠" if age <= thr["market_days_amber"] else "🔴")
    as_of = f.get("market_as_of", "n/a")
    st.caption(f"{colour} Market data as of {as_of} · last refresh {f['market_ok'][:16].replace('T', ' ')} UTC")


def header(title: str) -> str:
    """Page header with company selector; returns the selected company id."""
    u = config.universe()
    names = {c["id"]: c["name"] for c in u["companies"]}
    left, right = st.columns([3, 2])
    with left:
        st.title(f"🛡️ {title}")
    with right:
        cid = st.selectbox("Borrower", list(names), index=list(names).index(u["primary"]),
                           format_func=lambda k: f"{names[k]} ({k})")
        freshness_badge()
    return cid


def footer() -> None:
    st.divider()
    st.caption(DISCLAIMER)
