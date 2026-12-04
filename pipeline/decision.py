"""Decision Desk helpers (Tracker steps 6.4 and 7.1).

* what_if()            re-scores one borrower with some indicator values changed, keeping the peer set,
                       knock-outs, weights and anchors fixed (model v1.0), and returns the new CDPS,
                       band, applied band and action.
* covenant_tests()     current value of each covenant metric against its illustrative threshold.
* monitoring_status()  the always-on monitoring triggers in config/covenants.yaml, evaluated now.
* memo_docx()          the credit memo as a Word document (bytes) for download from the dashboard.

All inputs are the pipeline outputs in data/processed; nothing here calls an LLM.
"""
from __future__ import annotations

import io
import json

import pandas as pd

from . import config, scoring

P = config.PROCESSED_DIR

# Numeric covenant tests: (covenant id, label, indicator code, operator, limit, unit)
TESTS = [
    ("COV_LEV", "Net debt / EBITDA (TTM)", "LS1", "<=", 3.0, "x"),
    ("COV_COVERAGE", "Interest cover, EBIT / finance cost (TTM)", "LS2", ">=", 3.0, "x"),
    ("COV_COVERAGE", "Cash DSCR (FY)", "LS3", ">=", 1.3, "x"),
    ("COV_CASH", "CFO / EBITDA (3-year average, proxy for rolling 12 months)", "CF1", ">=", 0.5, "%"),
    ("COV_RPT", "Related-party exposure / net worth", "FR5", "<=", 0.25, "%"),
    ("COV_PLEDGE", "Promoter pledge (illustrative cap 25%)", "MK3", "<=", 0.25, "%"),
    ("COV_RATING", "Rating action signal, 12 months (20 = stable or reaffirmed; 60+ = negative outlook, watch or downgrade)", "MK4", "<=", 20.0, ""),
]
NO_DATA = {
    "COV_AGEING": "Needs the borrower's receivable and contract-asset ageing report (not public).",
    "COV_PROCEEDS": "Needs a statement of use of monetisation proceeds from the borrower.",
}


def override(cid: str) -> dict | None:
    """Analyst override recorded in data/raw/analyst_overrides.csv (human-in-the-loop; at most one band)."""
    f = config.RAW_DIR / "analyst_overrides.csv"
    if not f.exists():
        return None
    o = pd.read_csv(f)
    o = o[(o["id"] == cid) & (o["status"].isin(["proposed", "approved"]))]
    return None if o.empty else o.iloc[-1].to_dict()


def _latest() -> pd.DataFrame:
    return pd.read_csv(P / "cdps_latest.csv")


def _indicators() -> pd.DataFrame:
    return pd.read_csv(P / "cdps_indicators.csv")


def fmt(v, unit: str) -> str:
    if v is None or pd.isna(v):
        return "n/a"
    if unit == "%":
        return f"{v:.0%}"
    if unit == "x":
        return f"{v:.2f}x"
    return f"{v:.0f}" if float(v).is_integer() else f"{v:.2f}"


def what_if(cid: str, overrides: dict[str, float | None]) -> dict:
    """Re-score `cid` with `overrides` (indicator code -> value). Peers keep their current values."""
    ind = _indicators()
    lat = _latest().set_index("id")
    specs = config.indicator_specs()
    kos = [k for k in str(lat.loc[cid, "knock_outs"]).split(";") if k and k != "nan"]
    if "MK3" in overrides and overrides["MK3"] is not None:      # the pledge knock-out follows the pledge value
        kos = [k for k in kos if k != "KO6"] + (["KO6"] if overrides["MK3"] > 0.5 else [])
    scores, values = {}, {}
    for _, r in ind[ind["id"] == cid].iterrows():
        code = r["code"]
        v = overrides.get(code, None if pd.isna(r["value"]) else float(r["value"]))
        peers = ind[(ind["code"] == code) & (ind["id"] != cid)]["value"].dropna().tolist()
        scores[code] = scoring.indicator_score(code, v, peers, specs)
        values[code] = v
    res = scoring.compute_cdps(scores, kos)
    prev = lat.loc[cid, "previous_cdps"]
    traj = scoring.trajectory(res.final, None if pd.isna(prev) else float(prev))
    dec = scoring.decision(res.band, traj, res.knock_outs)
    return {"cdps": res.final, "band": res.band, "trajectory": traj, "applied_band": dec["applied_band"],
            "action": dec["action"], "limit_stance": dec["limit_stance"], "pricing": dec["pricing"],
            "pillars": {p: (round(x.score, 1) if x.score is not None else None) for p, x in res.pillars.items()},
            "floor": res.floor, "values": values}


def covenant_tests(cid: str) -> pd.DataFrame:
    ind = _indicators()
    v = ind[ind["id"] == cid].set_index("code")["value"]
    lat = _latest().set_index("id")
    proposed = set(str(lat.loc[cid, "covenants"]).split(";"))
    names = {c["id"]: c["name"] for c in config.covenants()["covenants"]}
    rows = []
    for cov, label, code, op, lim, unit in TESTS:
        val = v.get(code)
        if val is None or pd.isna(val):
            status, headroom = "No data", None
        else:
            okk = val <= lim if op == "<=" else val >= lim
            status = "Within" if okk else "Breach"
            headroom = (lim - val) if op == "<=" else (val - lim)
        rows.append({"covenant": cov, "name": names.get(cov, cov), "test": label, "indicator": code,
                     "current": fmt(val, unit), "threshold": f"{op} {fmt(lim, unit)}",
                     "headroom": None if headroom is None else round(float(headroom), 3),
                     "status": status, "proposed": cov in proposed})
    for cov, why in NO_DATA.items():
        rows.append({"covenant": cov, "name": names.get(cov, cov), "test": why, "indicator": "",
                     "current": "n/a", "threshold": "per covenant", "headroom": None, "status": "Borrower data needed",
                     "proposed": cov in proposed})
    return pd.DataFrame(rows)


def monitoring_status(cid: str) -> pd.DataFrame:
    """Evaluate the four always-on triggers now."""
    lat = _latest().set_index("id").loc[cid]
    al = P / "alerts.csv"
    alerts = pd.read_csv(al) if al.exists() else pd.DataFrame(columns=["id", "rule", "date", "detail"])
    alerts = alerts[alerts["id"] == cid]
    a = pd.read_csv(P / "analysis_annual.csv")
    a = a[a["id"] == cid].set_index("fy")
    dso = None
    if {"FY25", "FY26"} <= set(a.index):
        dso = a.loc["FY26", "dso_incl_ca"] - a.loc["FY25", "dso_incl_ca"]
    prev = lat["previous_cdps"]
    rise = None if pd.isna(prev) else float(lat["cdps"]) - float(prev)

    def last(rule: str) -> str:
        x = alerts[alerts["rule"] == rule]
        return "; ".join(f"{r.date}: {r.detail}" for r in x.tail(2).itertuples()) or "none raised"

    kos = str(lat["knock_outs"]) if isinstance(lat["knock_outs"], str) else ""
    return pd.DataFrame([
        {"trigger": "CDPS rises 5 points or more in a quarter",
         "current": f"{rise:+.1f} vs {lat['trajectory_basis']}" if rise is not None else "n/a",
         "status": "Triggered" if rise is not None and rise >= 5 else "Not triggered", "alerts": last("QTR")},
        {"trigger": "Band change", "current": f"{lat['band']} (applied {lat['applied_band']})",
         "status": "Triggered" if alerts["rule"].eq("BAND").any() else "Not triggered", "alerts": last("BAND")},
        {"trigger": "DSO up 20 days or more year on year",
         "current": f"{dso:+.0f} days (FY26 vs FY25, incl. contract assets)" if dso is not None else "n/a",
         "status": "Triggered" if dso is not None and dso >= 20 else "Not triggered", "alerts": "annual check"},
        {"trigger": "Any knock-out trigger", "current": kos or "none",
         "status": "Triggered" if kos else "Not triggered", "alerts": last("KO")},
    ])


def memo_docx(cid: str) -> bytes:
    """Credit memo as a .docx (python-docx), built from cdps_latest, narratives.json and the tests above."""
    from docx import Document
    from docx.shared import Pt

    lat = _latest().set_index("id").loc[cid]
    nar_path = P / "narratives.json"
    n = json.loads(nar_path.read_text(encoding="utf-8")).get(cid, {}) if nar_path.exists() else {}
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Arial", Pt(10.5)
    doc.add_heading(f"Credit memo: {lat['name']}", level=1)
    doc.add_paragraph(f"As of {lat['as_of']} · Credit Sentinel AI model v{lat['model_version']} · "
                      f"narrative source: {n.get('status', 'n/a')}")
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for k, v in [("CDPS (0-100)", f"{lat['cdps']:.1f}"), ("Band", lat["band"]),
                 ("Trajectory", f"{lat['trajectory']} (previous {lat['previous_cdps']:.1f}; {lat['trajectory_basis']})"),
                 ("Applied band", lat["applied_band"]), ("Action", lat["action"]), ("Limit stance", lat["limit_stance"]),
                 ("Pricing guidance", lat["pricing"]), ("Monitoring", lat["monitoring"]),
                 ("Knock-outs", lat["knock_outs"] if isinstance(lat["knock_outs"], str) else "none")]:
        c = t.add_row().cells
        c[0].text, c[1].text = k, str(v)
    doc.add_heading("Summary", level=2)
    doc.add_paragraph(n.get("memo", ""))
    if n.get("insights"):
        doc.add_heading("Key findings", level=2)
        for i in n["insights"]:
            doc.add_paragraph(f"[{i.get('pillar', '')}] {i.get('text', '')}", style="List Bullet")
    if n.get("investigate"):
        doc.add_heading("Investigate next", level=2)
        for i in n["investigate"]:
            doc.add_paragraph(f"{i.get('item', '')}: {i.get('evidence_to_request', '')}", style="List Bullet")
    doc.add_heading("Covenant tests (current values)", level=2)
    ct = covenant_tests(cid)
    t2 = doc.add_table(rows=1, cols=5)
    t2.style = "Table Grid"
    for c, h in zip(t2.rows[0].cells, ["Covenant", "Test", "Current", "Threshold", "Status"], strict=True):
        c.text = h
    for r in ct.itertuples():
        c = t2.add_row().cells
        c[0].text, c[1].text, c[2].text, c[3].text, c[4].text = r.covenant, r.test, r.current, r.threshold, r.status
    doc.add_paragraph()
    doc.add_paragraph("Academic decision-support prototype on public data. Forensic indicators are signals that "
                      "warrant investigation, not findings of wrongdoing. Pricing and covenant thresholds are "
                      "illustrative and subject to the lender's policy.").runs[0].italic = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
