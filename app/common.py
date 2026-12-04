"""Shared helpers for the Streamlit pages: data loading, borrower selector, freshness badge, exhibits.

Uses only long-standing Streamlit APIs (no width/use_container_width arguments, no experimental
calls) so the pages run on Streamlit 1.37 and on current releases alike.
"""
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

from pipeline import config, exhibits  # noqa: E402

BAND_COLOURS = {b["name"]: b["colour"] for b in config.weights()["bands"]}
NAVY = "#1F3864"
DISCLAIMER = ("Credit Sentinel AI is an academic decision-support prototype built on public data. "
              "Forensic indicators are signals that warrant investigation, not findings of wrongdoing. "
              "Pricing and covenant outputs are illustrative and subject to the lender's policy. "
              "Not investment or lending advice.")


def setup(title: str) -> None:
    st.set_page_config(page_title=f"Credit Sentinel AI · {title}", page_icon="🛡️", layout="wide")
    st.markdown(
        "<style>.block-container{padding-top:1.2rem;padding-bottom:1rem}"
        "div[data-testid='stMetricValue']{font-size:1.45rem}"
        ".chip{display:inline-block;padding:2px 10px;border-radius:12px;color:white;font-weight:600;font-size:0.85rem}"
        ".verdict{background:#F2F4F7;border-left:5px solid " + NAVY + ";padding:0.6rem 0.9rem;border-radius:4px;"
        "font-size:1.02rem;margin:0.3rem 0 0.6rem 0}</style>", unsafe_allow_html=True)


def _mtime(rel: str) -> float:
    p = ROOT / rel
    return p.stat().st_mtime if p.exists() else 0.0


@st.cache_data(ttl=600)
def _load_csv(rel: str, mtime: float) -> pd.DataFrame | None:
    p = ROOT / rel
    if not p.exists():
        return None
    try:
        return pd.read_csv(p)
    except pd.errors.ParserError:      # e.g. an old ragged log: show what can be read
        return pd.read_csv(p, engine="python", on_bad_lines="skip")
    except pd.errors.EmptyDataError:
        return None


def load_csv(rel: str) -> pd.DataFrame | None:
    """Cached read that refreshes as soon as the file changes (the cache key includes its mtime)."""
    return _load_csv(rel, _mtime(rel))


@st.cache_data(ttl=600)
def _load_json(rel: str, mtime: float) -> dict:
    p = ROOT / rel
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def load_json(rel: str) -> dict:
    return _load_json(rel, _mtime(rel))


def freshness() -> dict:
    return load_json("data/processed/freshness.json")


@st.cache_data(ttl=600)
def _exhibit(name: str, cid: str, mtime: float) -> bytes:
    return exhibits.exhibit(name, cid)


def show(name: str, cid: str, caption: str | None = None) -> None:
    """Draw a named exhibit (same picture as the static snapshot)."""
    st.image(_exhibit(name, cid, _mtime("data/processed/cdps_latest.csv")), caption=caption)


def _age_days(ts: str | None) -> float | None:
    if not ts:
        return None
    try:
        t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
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
    fund = str(f.get("fundamentals_ok", ""))[:10] or "n/a"
    st.caption(f"{colour} Market data to {as_of} · prices refreshed {str(f['market_ok'])[:16].replace('T', ' ')} UTC"
               f" · financials refreshed {fund}")


def companies() -> dict[str, str]:
    return {c["id"]: c["name"] for c in config.universe()["companies"]}


def header(title: str, question: str = "") -> str:
    """Page header with the borrower selector (remembered across pages); returns the borrower id."""
    names = companies()
    ids = list(names)
    current = st.session_state.get("borrower", config.universe()["primary"])
    left, right = st.columns([3, 2])
    with left:
        st.title(f"🛡️ {title}")
        if question:
            st.caption(question)
    with right:
        cid = st.selectbox("Borrower", ids, index=ids.index(current) if current in ids else 0,
                           format_func=lambda k: f"{names[k]} ({k})")
        freshness_badge()
    st.session_state["borrower"] = cid
    return cid


def latest(cid: str) -> pd.Series | None:
    d = load_csv("data/processed/cdps_latest.csv")
    if d is None or cid not in set(d["id"]):
        return None
    return d.set_index("id").loc[cid]


def chip(text: str, colour: str) -> str:
    return f"<span class='chip' style='background:{colour}'>{text}</span>"


def kos_text(row: pd.Series) -> str:
    k = row.get("knock_outs")
    return k if isinstance(k, str) and k else "None"


def fmt_num(v, unit: str = "", digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "n/a"
    if unit == "%":
        return f"{v:.0%}"
    if unit == "x":
        return f"{v:.{digits}f}x"
    return f"{v:,.{digits}f}{unit}"


def indicator_values(cid: str) -> dict[str, float]:
    d = load_csv("data/processed/cdps_indicators.csv")
    if d is None:
        return {}
    d = d[d["id"] == cid]
    return {r.code: r.value for r in d.itertuples() if pd.notna(r.value)}


def no_scores() -> None:
    st.info("Scores appear here after the first full pipeline run (refresh-results). "
            "Run it from the repository's Actions tab.")


def footer() -> None:
    st.divider()
    f = freshness()
    st.caption(f"{DISCLAIMER} · Model v{config.weights()['model_version']} · last results run "
               f"{str(f.get('last_results_run', 'n/a'))[:16].replace('T', ' ')} UTC")
