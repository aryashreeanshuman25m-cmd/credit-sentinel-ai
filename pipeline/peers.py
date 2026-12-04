"""Peer insights (Tracker step 7.2): risk archetypes, opportunity flags and differentiators.

Archetypes are rule-based on the pillar scores (0-100 risk points) so they are reproducible:
  Leverage-stretched     LS pillar >= 55
  Cash-flow strained     CF pillar >= 55
  Earnings-quality watch EQ pillar >= 55
  Forensic watch         FR pillar >= 55
  Event-driven           an active knock-out (regulatory, rating, pledge or audit)
  Resilient              no pillar >= 40 and no knock-out
A borrower can carry several labels; "Mixed signals" is used when none applies.

Opportunity (where exposure can grow) = Low band, or Moderate band with an improving trajectory and
no knock-out; "Hold" = Moderate otherwise; "Contain" = Elevated or High.
"""
from __future__ import annotations

import pandas as pd

from . import config

RULES = [("LS", "Leverage-stretched"), ("CF", "Cash-flow strained"), ("EQ", "Earnings-quality watch"),
         ("FR", "Forensic watch")]
STRETCH, RESILIENT = 55.0, 40.0


def archetype(r: pd.Series) -> str:
    labels = [lab for p, lab in RULES if pd.notna(r.get(f"pillar_{p}")) and r[f"pillar_{p}"] >= STRETCH]
    kos = r.get("knock_outs")
    if isinstance(kos, str) and kos:
        labels.append("Event-driven")
    pil = [r.get(f"pillar_{p}") for p in config.weights()["pillar_weights"]]
    if not labels and all(pd.isna(v) or v < RESILIENT for v in pil):
        labels.append("Resilient")
    return " + ".join(labels) if labels else "Mixed signals"


def stance(r: pd.Series) -> str:
    kos = isinstance(r.get("knock_outs"), str) and bool(r.get("knock_outs"))
    if r["band"] == "Low" and not kos:
        return "Grow"
    if r["band"] == "Moderate" and r["trajectory"] == "Improving" and not kos:
        return "Grow selectively"
    if r["band"] == "Moderate" and r["applied_band"] == "Moderate":
        return "Hold"
    return "Contain"


def table(latest: pd.DataFrame | None = None) -> pd.DataFrame:
    lat = latest if latest is not None else pd.read_csv(config.PROCESSED_DIR / "cdps_latest.csv")
    names = {p: b["name"] for p, b in config.anchors()["pillars"].items()}
    out = []
    for _, r in lat.sort_values("cdps").iterrows():
        pil = {p: r.get(f"pillar_{p}") for p in config.weights()["pillar_weights"]}
        known = {p: v for p, v in pil.items() if pd.notna(v)}
        worst = max(known, key=known.get) if known else None
        best = min(known, key=known.get) if known else None
        out.append({"rank": len(out) + 1, "id": r["id"], "cdps": round(float(r["cdps"]), 1), "band": r["band"],
                    "trajectory": r["trajectory"], "archetype": archetype(r), "portfolio_stance": stance(r),
                    "weakest_pillar": f"{names[worst]} ({known[worst]:.0f})" if worst else "n/a",
                    "strongest_pillar": f"{names[best]} ({known[best]:.0f})" if best else "n/a",
                    "knock_outs": r["knock_outs"] if isinstance(r["knock_outs"], str) else ""})
    return pd.DataFrame(out)


def differentiators(ind: pd.DataFrame | None = None, k: int = 6) -> pd.DataFrame:
    """Indicators with the widest spread of risk scores across the peer set (what separates them)."""
    ind = ind if ind is not None else pd.read_csv(config.PROCESSED_DIR / "cdps_indicators.csv")
    t = ind.pivot(index="code", columns="id", values="score")
    spread = (t.max(axis=1) - t.min(axis=1)).sort_values(ascending=False).head(k)
    names = ind.drop_duplicates("code").set_index("code")["name"]
    rows = []
    for code, s in spread.items():
        row = t.loc[code]
        rows.append({"indicator": code, "name": names[code], "spread": round(float(s), 0),
                     "lowest_risk": row.idxmin(), "highest_risk": row.idxmax()})
    return pd.DataFrame(rows)
