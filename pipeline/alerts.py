"""Alerts (Tracker step 6.7).

Rebuilds data/processed/alerts.csv from the dated CDPS snapshots in data/history on every run, so
re-running a refresh never duplicates an alert. An alert is raised when, between two consecutive
snapshots, a borrower's
  * band changes                      (rule BAND)
  * CDPS moves by 5 points or more     (rule MOVE, either direction)
  * a knock-out becomes active         (rule KO)
and, for the latest snapshot only, when CDPS has risen 5+ points against the newest snapshot at least
90 days old (rule QTR, the "5 points in a quarter" monitoring trigger in config/covenants.yaml).

Alerts dated on the latest snapshot that were not in the previous alerts.csv are "new": they are
written to .alerts_new.md at the repository root (git-ignored), which the refresh workflows turn into
a GitHub issue. GitHub e-mails the repository owner about new issues, which gives an optional e-mail
alert with no extra secrets.
"""
from __future__ import annotations

import pandas as pd

from . import config
from ._stage import ok, pending

ALERTS = config.PROCESSED_DIR / "alerts.csv"
NEW_NOTE = config.ROOT / ".alerts_new.md"
COLUMNS = ["date", "id", "rule", "severity", "cdps_prev", "cdps", "band_prev", "band", "detail", "compared_with"]
MOVE, QTR_DAYS = 5.0, 90
BAND_ORDER = [b["name"] for b in config.weights()["bands"]]


def _kos(x) -> set[str]:
    return {k for k in str(x).split(";") if k and k != "nan"} if isinstance(x, str) else set()


def compare(prev: pd.DataFrame, cur: pd.DataFrame, date: str, compared_with: str,
            rules: tuple[str, ...] = ("BAND", "MOVE", "KO")) -> list[dict]:
    """Alerts for every borrower present in both snapshots."""
    out = []
    p = prev.set_index("id")
    for _, r in cur.iterrows():
        if r["id"] not in p.index:
            continue
        q = p.loc[r["id"]]
        base = {"date": date, "id": r["id"], "cdps_prev": round(float(q["cdps"]), 2), "cdps": round(float(r["cdps"]), 2),
                "band_prev": q["band"], "band": r["band"], "compared_with": compared_with}
        delta = float(r["cdps"]) - float(q["cdps"])
        if "BAND" in rules and r["band"] != q["band"]:
            worse = BAND_ORDER.index(r["band"]) > BAND_ORDER.index(q["band"]) if q["band"] in BAND_ORDER else True
            out.append({**base, "rule": "BAND", "severity": "high" if worse else "info",
                        "detail": f"band {q['band']} -> {r['band']}"})
        if "MOVE" in rules and abs(delta) >= MOVE:
            out.append({**base, "rule": "MOVE", "severity": "high" if delta > 0 else "info",
                        "detail": f"CDPS {'up' if delta > 0 else 'down'} {abs(delta):.1f} points"})
        if "QTR" in rules and delta >= MOVE:
            out.append({**base, "rule": "QTR", "severity": "high",
                        "detail": f"CDPS up {delta:.1f} points in a quarter or more"})
        if "KO" in rules:
            new = _kos(r.get("knock_outs")) - _kos(q.get("knock_outs"))
            if new:
                out.append({**base, "rule": "KO", "severity": "high",
                            "detail": "knock-out now active: " + ", ".join(sorted(new))})
    return out


def snapshots(as_of: str | None = None) -> list[tuple[str, pd.DataFrame]]:
    """Dated snapshots in date order, ignoring any dated after `as_of`."""
    as_of = as_of or config.today_ist()
    out = []
    for s in sorted(config.HISTORY_DIR.glob("cdps_*.csv")):
        d = s.stem[5:]
        try:
            pd.Timestamp(d)
        except ValueError:
            continue
        if d <= as_of:
            out.append((d, pd.read_csv(s)))
    return out


def build(as_of: str | None = None) -> pd.DataFrame:
    snaps = snapshots(as_of)
    rows: list[dict] = []
    for (d0, s0), (d1, s1) in zip(snaps, snaps[1:], strict=False):
        rows += compare(s0, s1, d1, d0)
    if snaps:
        d_last, s_last = snaps[-1]
        old = [(d, s) for d, s in snaps if pd.Timestamp(d) <= pd.Timestamp(d_last) - pd.Timedelta(days=QTR_DAYS)]
        if old:
            rows += compare(old[-1][1], s_last, d_last, old[-1][0], rules=("QTR",))
    return pd.DataFrame(rows, columns=COLUMNS)


def new_alerts(before: pd.DataFrame, after: pd.DataFrame) -> pd.DataFrame:
    if after.empty:
        return after
    latest = after[after["date"] == after["date"].max()]
    if before is None or before.empty:
        return latest
    key = ["date", "id", "rule", "detail"]
    seen = set(map(tuple, before.reindex(columns=key).astype(str).values))
    return latest[[tuple(v) not in seen for v in latest[key].astype(str).values]]


def note(new: pd.DataFrame) -> str:
    lines = ["Credit Sentinel AI raised new alerts in the latest refresh:", "",
             "| Date | Borrower | Rule | Detail | CDPS | Band |", "|---|---|---|---|---|---|"]
    for r in new.itertuples():
        lines.append(f"| {r.date} | {r.id} | {r.rule} | {r.detail} | {r.cdps_prev:.1f} -> {r.cdps:.1f} | "
                     f"{r.band_prev} -> {r.band} |")
    lines += ["", "Open the dashboard's Credit Cockpit for the drivers and the Decision Desk for the action.",
              "Signals warrant investigation; they are not findings."]
    return "\n".join(lines)


def run() -> dict:
    snaps = snapshots()
    if len(snaps) < 2:
        return pending("alerts", "6.7", "needs two CDPS snapshots")
    before = pd.read_csv(ALERTS) if ALERTS.exists() else pd.DataFrame(columns=COLUMNS)
    after = build()
    after.to_csv(ALERTS, index=False)
    new = new_alerts(before, after)
    if len(new):
        NEW_NOTE.write_text(note(new), encoding="utf-8")
    elif NEW_NOTE.exists():
        NEW_NOTE.unlink()
    return ok("alerts", alerts_total=len(after), new_alerts=len(new),
              note=f"{len(new)} new alert(s) on {snaps[-1][0]}" if len(new) else "no new alerts")
