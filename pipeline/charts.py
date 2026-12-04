"""Exhibit charts shared by the Streamlit dashboard and the static HTML snapshot (Tracker 6.2-6.5, 6.8).

Every function takes data frames (already loaded by the caller) and returns PNG bytes, so the same
picture appears on the live dashboard and in the fallback snapshot. Matplotlib only (Agg backend).

Design rules (dataviz method): one value axis; thin marks; recessive grid; the selected borrower in
the primary navy, peers in grey (focus + context instead of five competing hues); band colours only
where they mean a band; direct labels on the few points that matter; text in text colours.
"""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Wedge  # noqa: E402

from . import config  # noqa: E402

NAVY, GREY, LIGHT, INK, INK2 = "#1F3864", "#B8BEC8", "#E6E9EE", "#1A1A1A", "#5A6472"
SERIES = ["#257de0", "#f47230", "#00b894"]          # validated categorical slots 1-3
BANDS = config.weights()["bands"]
BAND_COLOUR = {b["name"]: b["colour"] for b in BANDS}

plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
    "axes.edgecolor": LIGHT, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": LIGHT,
    "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False, "figure.dpi": 100,
})


def png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def empty(msg: str, size=(5.6, 1.2)) -> bytes:
    fig, ax = plt.subplots(figsize=size)
    ax.axis("off")
    ax.text(0.5, 0.5, msg, ha="center", va="center", color=INK2)
    return png(fig)


# ---------------------------------------------------------------- cockpit
def gauge(score: float, band: str) -> bytes:
    """Semicircular CDPS gauge with the four bands and a needle."""
    fig, ax = plt.subplots(figsize=(3.6, 2.1))
    ax.set_aspect("equal")
    ax.axis("off")
    lo = 0
    for b in BANDS:
        hi = b["upper"]
        ax.add_patch(Wedge((0, 0), 1.0, 180 - hi * 1.8, 180 - lo * 1.8, width=0.22, facecolor=b["colour"],
                           edgecolor="white", linewidth=2, alpha=0.9))
        mid = np.deg2rad(180 - (lo + hi) / 2 * 1.8)
        ax.text(1.17 * np.cos(mid), 1.17 * np.sin(mid), b["name"], ha="center", va="center", fontsize=7, color=INK2)
        lo = hi
    a = np.deg2rad(180 - max(0.0, min(100.0, score)) * 1.8)
    ax.plot([0, 0.74 * np.cos(a)], [0, 0.74 * np.sin(a)], color=INK, linewidth=2.2, solid_capstyle="round")
    ax.add_patch(plt.Circle((0, 0), 0.05, color=INK))
    ax.text(0, -0.2, f"{score:.0f}", ha="center", va="center", fontsize=22, fontweight="bold", color=INK)
    ax.text(0, -0.42, band.upper(), ha="center", va="center", fontsize=9, fontweight="bold", color=BAND_COLOUR.get(band, INK))
    ax.set_xlim(-1.35, 1.35)
    ax.set_ylim(-0.55, 1.3)
    return png(fig)


def pillar_bars(row: pd.Series) -> bytes:
    """Pillar risk scores (0-100) with weight labels; band boundaries as faint guides."""
    w = config.weights()["pillar_weights"]
    names = {p: b["name"] for p, b in config.anchors()["pillars"].items()}
    ps = list(w)[::-1]
    vals = [row.get(f"pillar_{p}") for p in ps]
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    for i, v in enumerate(vals):
        if v is None or pd.isna(v):
            ax.text(1, i, "no data", va="center", color=INK2)
            continue
        ax.barh(i, v, height=0.55, color=NAVY)
        ax.text(v + 1.5, i, f"{v:.0f}", va="center", fontsize=9, color=INK)
    for b in BANDS[:-1]:
        ax.axvline(b["upper"], color=b["colour"], linewidth=0.8, linestyle=(0, (3, 3)), alpha=0.7)
    ax.set_yticks(range(len(ps)), [f"{names[p]} ({w[p]:.0%})" for p in ps])
    ax.set_xlim(0, 105)
    ax.grid(axis="y", visible=False)
    ax.set_title("Pillar risk scores (0 = safe, 100 = high risk)")
    return png(fig)


def drivers_bar(ind: pd.DataFrame, k: int = 8) -> bytes:
    """Points each indicator adds to the CDPS (largest first)."""
    d = ind.sort_values("contribution", ascending=False).head(k).iloc[::-1]
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    ax.barh(range(len(d)), d["contribution"], height=0.55, color=NAVY)
    for i, (c, v) in enumerate(zip(d["contribution"], d["value"], strict=True)):
        ax.text(c + 0.08, i, f"{c:.1f} pts  (value {v:.3g})" if pd.notna(v) else f"{c:.1f} pts", va="center",
                fontsize=8, color=INK2)
    ax.set_yticks(range(len(d)), [f"{c} {n[:34]}" for c, n in zip(d["code"], d["name"], strict=True)], fontsize=8)
    ax.set_xlim(0, max(d["contribution"].max() * 1.6, 1))
    ax.grid(axis="y", visible=False)
    ax.set_title("What drives the score: CDPS points added by indicator")
    return png(fig)


def cdps_trend(annual: pd.DataFrame, latest: pd.Series, events: pd.DataFrame | None) -> bytes:
    """Annual CDPS (FY22-FY26, fiscal-year ends) plus today's score, with material events as markers."""
    a = annual.copy()
    a["date"] = pd.to_datetime("20" + a["fy"].str[2:] + "-03-31")
    fig, ax = plt.subplots(figsize=(9, 3.0))
    lo = 0
    for b in BANDS:
        ax.axhspan(lo, b["upper"], color=b["colour"], alpha=0.06, linewidth=0)
        lo = b["upper"]
    ax.plot(a["date"], a["cdps"], color=NAVY, linewidth=2, marker="o", markersize=5, label="CDPS at fiscal-year end")
    t = pd.Timestamp(latest["as_of"])
    ax.plot([a["date"].iloc[-1], t], [a["cdps"].iloc[-1], latest["cdps"]], color=NAVY, linewidth=1.5, linestyle=":")
    ax.plot([t], [latest["cdps"]], marker="D", markersize=7, color=BAND_COLOUR.get(latest["band"], NAVY))
    ax.annotate(f"today {latest['cdps']:.0f}", (t, latest["cdps"]), textcoords="offset points", xytext=(6, 6),
                fontsize=8, color=INK)
    for x, y in zip(a["date"], a["cdps"], strict=True):
        ax.annotate(f"{y:.0f}", (x, y), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8, color=INK2)
    if events is not None and len(events):
        e = events.copy()
        e["date"] = pd.to_datetime(e["date"], errors="coerce")
        e = e[(e["date"] >= a["date"].min() - pd.Timedelta(days=200)) & (e["date"] <= t)]
        marker = {"rating": "v", "audit": "s", "regulatory": "X", "governance": "X", "monetisation": "^"}
        for _, r in e.iterrows():
            ax.plot([r["date"]], [3], marker=marker.get(r["type"], "o"), color=INK2, markersize=6, alpha=0.8)
        ax.text(a["date"].min(), 8, "events: ▼ rating  ■ audit  ✕ regulatory/governance  ▲ monetisation  ● other",
                fontsize=7, color=INK2)
    ax.set_ylim(0, 100)
    ax.set_ylabel("CDPS")
    ax.set_title("CDPS trend with material events (shaded = bands)")
    return png(fig)


# ---------------------------------------------------------------- earnings quality
def profit_bridge(b: pd.DataFrame) -> bytes:
    b = b.sort_values("fy")
    x = np.arange(len(b))
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    parts = [("core_operating_pbt", "Core operating PBT", NAVY), ("other_income_ordinary", "Other income", SERIES[1]),
             ("exceptional_items", "Exceptional items", SERIES[2])]
    pos, neg = np.zeros(len(b)), np.zeros(len(b))
    for col, lab, colour in parts:
        v = b[col].fillna(0).to_numpy()
        base = np.where(v >= 0, pos, neg)
        ax.bar(x, v, bottom=base, width=0.6, color=colour, label=lab, edgecolor="white", linewidth=1)
        pos, neg = pos + np.where(v >= 0, v, 0), neg + np.where(v < 0, v, 0)
    ax.plot(x, b["pbt"], color=INK, marker="_", markersize=18, linewidth=0, label="Reported PBT")
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_xticks(x, b["fy"])
    ax.set_ylabel("Rs crore")
    ax.legend(fontsize=7, ncol=4, loc="upper left", bbox_to_anchor=(0, -0.12))
    ax.set_title("Where profit before tax comes from")
    return png(fig)


def mscore(m: pd.DataFrame) -> bytes:
    m = m.sort_values("fy")
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    d = m.dropna(subset=["benD_M"])
    s = m.dropna(subset=["benS_M"])
    ax.plot(s["fy"], s["benS_M"], color=GREY, linewidth=1.5, marker="o", markersize=3, label="summary basis")
    ax.plot(d["fy"], d["benD_M"], color=NAVY, linewidth=2, marker="o", markersize=4, label="detail basis")
    ax.axhline(-1.78, color=BAND_COLOUR["High"], linewidth=0.9, linestyle="--")
    ax.axhline(-2.22, color=BAND_COLOUR["Elevated"], linewidth=0.9, linestyle="--")
    ax.text(0.01, -1.72, "-1.78 likely manipulator", transform=ax.get_yaxis_transform(), fontsize=7, color=INK2)
    ax.text(0.01, -2.16, "-2.22 watch", transform=ax.get_yaxis_transform(), fontsize=7, color=INK2)
    ax.tick_params(axis="x", labelsize=7, rotation=0)
    ax.legend(fontsize=7, loc="lower left")
    ax.set_title("Beneish M-score")
    return png(fig)


def benford(r: pd.Series) -> bytes:
    d = np.arange(1, 10)
    exp = np.log10(1 + 1 / d)
    act = np.array([r[f"p{i}"] for i in d])
    fig, ax = plt.subplots(figsize=(5.6, 2.6))
    ax.bar(d, act, width=0.6, color=NAVY, label="reported figures")
    ax.plot(d, exp, color=SERIES[1], marker="o", markersize=4, linewidth=1.5, label="Benford expected")
    ax.set_xticks(d)
    ax.set_xlabel("first digit")
    ax.legend(fontsize=7)
    ax.set_title(f"Benford first-digit test (MAD {r['mad']:.4f} vs expected {r['mad_expected']:.4f})")
    return png(fig)


# ---------------------------------------------------------------- cash flow
def cash_conversion(a: pd.DataFrame) -> bytes:
    a = a[a["has_detail"]].sort_values("fy") if a["has_detail"].any() else a.sort_values("fy").tail(5)
    x = np.arange(len(a))
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    for i, (col, lab, colour) in enumerate([("ebitda", "EBITDA", GREY), ("pat", "PAT", SERIES[0]), ("cfo", "CFO", NAVY)]):
        ax.bar(x + (i - 1) * 0.26, a[col], width=0.25, color=colour, label=lab)
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_xticks(x, a["fy"])
    ax.set_ylabel("Rs crore")
    ax.legend(fontsize=7, ncol=3)
    ax.set_title("Is profit turning into cash? EBITDA, PAT and operating cash flow")
    return png(fig)


def wc_days(a: pd.DataFrame) -> bytes:
    a = a[a["has_detail"]].sort_values("fy")
    fig, ax = plt.subplots(figsize=(5.6, 2.9))
    for col, lab, colour, lw in [("dso_incl_ca", "DSO incl. contract assets", NAVY, 2),
                                 ("dio", "Inventory days", SERIES[2], 1.3), ("dpo", "Payable days", SERIES[1], 1.3),
                                 ("ccc_incl_ca", "Cash conversion cycle", INK2, 1.3)]:
        if col in a and a[col].notna().any():
            ax.plot(a["fy"], a[col], color=colour, linewidth=lw, marker="o", markersize=3, label=lab)
            v = a[col].dropna()
            ax.annotate(f"{v.iloc[-1]:.0f}", (a.loc[v.index[-1], "fy"], v.iloc[-1]), textcoords="offset points",
                        xytext=(5, 0), fontsize=7, color=colour, va="center")
    ax.set_ylabel("days")
    ax.legend(fontsize=7, ncol=2, loc="upper left")
    ax.set_title("Working-capital days")
    return png(fig)


def halfyear_cfo(h: pd.DataFrame) -> bytes:
    if h is None or h.empty:
        return empty("No half-year cash-flow statement for this borrower yet.")
    h = h.sort_values("period_end")
    fig, ax = plt.subplots(figsize=(5.6, 2.4))
    colours = [NAVY if v >= 0 else BAND_COLOUR["High"] for v in h["cfo"].fillna(0)]
    labels = [f"{t} to {str(d)[:7]}\n({a})" for t, d, a in zip(h["period_type"], h["period_end"], h["audit_status"], strict=True)]
    ax.bar(labels, h["cfo"].fillna(0), color=colours, width=0.5)
    for i, v in enumerate(h["cfo"]):
        if pd.notna(v):
            ax.text(i, v, f"{v:,.0f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=8, color=INK)
        else:
            ax.text(i, 0, "not filed", ha="center", va="bottom", fontsize=8, color=INK2)
    ax.axhline(0, color=INK2, linewidth=0.8)
    ax.set_ylabel("Rs crore")
    ax.set_title("Operating cash flow: full year vs latest half year")
    return png(fig)


# ---------------------------------------------------------------- leverage
def leverage_ttm(q: pd.DataFrame, aq: pd.DataFrame) -> bytes:
    q = q.sort_values("period").copy()
    q["nd_ebitda"] = q["net_debt"] / q["ebitda_ttm"].where(q["ebitda_ttm"] > 0)
    q = q.merge(aq[["period", "icr_ebit_ttm"]], on="period", how="left").dropna(subset=["nd_ebitda"]).tail(10)
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.8))
    for ax, col, lim, lab, good_low in [(axes[0], "nd_ebitda", 3.0, "Net debt / EBITDA (TTM)", True),
                                         (axes[1], "icr_ebit_ttm", 3.0, "Interest cover EBIT / interest (TTM)", False)]:
        s = q.dropna(subset=[col])
        ax.plot(s["period"].str[:7], s[col], color=NAVY, linewidth=2, marker="o", markersize=3)
        ax.axhline(lim, color=BAND_COLOUR["High"], linewidth=0.9, linestyle="--")
        ax.text(0.01, lim, f" covenant {'<=' if good_low else '>='} {lim:.1f}x", transform=ax.get_yaxis_transform(),
                fontsize=7, color=INK2, va="bottom")
        if len(s):
            ax.annotate(f"{s[col].iloc[-1]:.2f}x", (s["period"].str[:7].iloc[-1], s[col].iloc[-1]),
                        textcoords="offset points", xytext=(4, 4), fontsize=8, color=INK)
        ax.set_title(lab)
        ax.tick_params(axis="x", labelsize=7, rotation=45)
    fig.tight_layout()
    return png(fig)


def distress(m: pd.DataFrame) -> bytes:
    m = m.dropna(subset=["altD_Z"]).sort_values("fy")
    if m.empty:
        return empty("Distress models need the detail basis (FY22 onwards).")
    fig, axes = plt.subplots(1, 2, figsize=(9, 2.6))
    axes[0].plot(m["fy"], m["altD_Z"], color=NAVY, linewidth=2, marker="o", markersize=4)
    axes[0].axhspan(0, 1.1, color=BAND_COLOUR["High"], alpha=0.08)
    axes[0].axhline(2.6, color=BAND_COLOUR["Low"], linewidth=0.9, linestyle="--")
    axes[0].text(0.01, 1.1, " distress < 1.1", transform=axes[0].get_yaxis_transform(), fontsize=7, color=INK2, va="bottom")
    axes[0].text(0.01, 2.6, " safe > 2.6", transform=axes[0].get_yaxis_transform(), fontsize=7, color=INK2, va="bottom")
    axes[0].set_title("Altman Z'' (emerging markets)")
    axes[1].plot(m["fy"], m["ohlD_P"], color=NAVY, linewidth=2, marker="o", markersize=4)
    axes[1].axhline(0.5, color=BAND_COLOUR["High"], linewidth=0.9, linestyle="--")
    axes[1].set_ylim(0, 1)
    axes[1].set_title("Ohlson O-score probability of distress")
    fig.tight_layout()
    return png(fig)


# ---------------------------------------------------------------- peers
def ranking(cdps: pd.DataFrame, cid: str) -> bytes:
    d = cdps.sort_values("cdps")
    fig, ax = plt.subplots(figsize=(5.6, 2.5))
    for i, r in enumerate(d.itertuples()):
        ax.barh(i, r.cdps, height=0.55, color=BAND_COLOUR.get(r.band, GREY), alpha=1.0 if r.id == cid else 0.45)
        ax.text(r.cdps + 1, i, f"{r.cdps:.0f} {r.band}" + (f" · {r.knock_outs}" if isinstance(r.knock_outs, str) else ""),
                va="center", fontsize=8, color=INK, fontweight="bold" if r.id == cid else "normal")
    ax.set_yticks(range(len(d)), d["id"])
    ax.set_xlim(0, 110)
    ax.grid(axis="y", visible=False)
    ax.set_title("CDPS ranking (lowest risk at the top)")
    ax.invert_yaxis()
    return png(fig)


def heatmap(ind: pd.DataFrame) -> bytes:
    """Indicator risk scores, company x indicator (0 good - 100 bad), sequential single hue."""
    t = ind.pivot(index="id", columns="code", values="score")
    order = [c for p in config.weights()["pillar_weights"] for c in config.anchors()["pillars"][p]["indicators"]]
    t = t.reindex(columns=[c for c in order if c in t.columns])
    fig, ax = plt.subplots(figsize=(10, 2.6))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("seq", ["#F4F8FD", "#84b9f3", "#2370cd", "#0e3d7e"])
    im = ax.imshow(t.to_numpy(dtype=float), cmap=cmap, vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(t.shape[1]), t.columns, fontsize=7)
    ax.set_yticks(range(t.shape[0]), t.index, fontsize=8)
    ax.grid(False)
    for i in range(t.shape[0]):
        for j in range(t.shape[1]):
            v = t.iat[i, j]
            ax.text(j, i, "–" if pd.isna(v) else f"{v:.0f}", ha="center", va="center", fontsize=6.5,
                    color="white" if pd.notna(v) and v > 55 else INK)
    x0 = 0
    for p in config.weights()["pillar_weights"]:
        n = sum(1 for c in config.anchors()["pillars"][p]["indicators"] if c in t.columns)
        ax.axvline(x0 - 0.5, color="white", linewidth=2.5)
        ax.text(x0 + n / 2 - 0.5, 1.02, p, ha="center", va="bottom", fontsize=8, fontweight="bold", color=INK2,
                transform=ax.get_xaxis_transform())
        x0 += n
    cb = fig.colorbar(im, ax=ax, fraction=0.02, pad=0.01)
    cb.ax.tick_params(labelsize=7)
    ax.set_title("Indicator risk scores (0 = good anchor, 100 = bad anchor)", pad=18)
    return png(fig)


def peer_scatter(cdps: pd.DataFrame, cid: str) -> bytes:
    fig, ax = plt.subplots(figsize=(5.6, 3.0))
    ax.axvspan(55, 100, color=BAND_COLOUR["Elevated"], alpha=0.05)
    ax.axhspan(55, 100, color=BAND_COLOUR["Elevated"], alpha=0.05)
    for r in cdps.itertuples():
        sel = r.id == cid
        ax.scatter(r.pillar_CF, r.pillar_LS, s=110 if sel else 60, color=NAVY if sel else GREY,
                   edgecolor="white", linewidth=1.5, zorder=3)
        ax.annotate(f"{r.id} ({r.cdps:.0f})", (r.pillar_CF, r.pillar_LS), textcoords="offset points", xytext=(7, 4),
                    fontsize=8, color=INK if sel else INK2, fontweight="bold" if sel else "normal")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Cash-flow pillar risk")
    ax.set_ylabel("Leverage & solvency pillar risk")
    ax.set_title("Cash flow vs leverage: where each borrower sits")
    return png(fig)


def backtest_auc(bm: pd.DataFrame) -> bytes:
    d = bm.sort_values("auc")
    fig, ax = plt.subplots(figsize=(5.6, 2.2))
    ax.barh(d["model"], d["auc"], height=0.5, color=[NAVY if "CDPS" in m else GREY for m in d["model"]])
    for i, v in enumerate(d["auc"]):
        ax.text(v + 0.01, i, f"{v:.2f}", va="center", fontsize=8)
    ax.axvline(0.5, color=INK2, linewidth=0.8, linestyle=":")
    ax.set_xlim(0, 1.05)
    ax.grid(axis="y", visible=False)
    ax.set_title("Back-test ranking power (AUC; 0.5 = coin toss)")
    return png(fig)
