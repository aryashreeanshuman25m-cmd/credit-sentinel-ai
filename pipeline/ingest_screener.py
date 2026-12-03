"""Fundamentals ingestion (Tracker steps 2.1-2.3).

Two input routes, both producing the same tidy long-format CSVs:

1. Screener page dumps  data/raw/screener/<ID>_screener_<YYYYMMDD>.txt
   (sections ## PL / ## BS / ## CF / ## RATIOS / ## QUARTERLY / ## SHAREHOLDING,
   each a CSV block transcribed verbatim from the consolidated company page).
2. Screener 'Export to Excel' workbooks  data/raw/exports/<ID>_<YYYYMMDD>.xlsx
   (sheet 'Data Sheet'), used when an analyst downloads the export manually.

Outputs (data/processed/):
  fundamentals_long.csv  id, statement, metric, period, period_type, value, source, accessed
  annual_<ID>.csv / quarterly_<ID>.csv  wide views for the workbook
  bs_check.csv           balance-sheet identity test per company-period
The newest file per company wins. Every row carries its source and access date.
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path

import pandas as pd

from . import config
from ._stage import ok, pending

SECTION_MAP = {"PL": ("pl", "annual"), "BS": ("bs", "annual"), "CF": ("cf", "annual"),
               "RATIOS": ("ratios", "annual"), "QUARTERLY": ("pl", "quarterly"),
               "SHAREHOLDING": ("shareholding", "quarterly")}
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
BS_LIAB = ["Equity Capital", "Reserves", "Borrowings", "Other Liabilities"]
BS_ASSET = ["Fixed Assets", "CWIP", "Investments", "Other Assets"]


def to_number(raw: str) -> float | None:
    """'1,39,183' -> 139183; '25%' -> 25.0; '-0' -> 0; '' -> None."""
    s = (raw or "").strip().replace(",", "").replace("%", "")
    if s in ("", "-", "--"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def period_to_date(label: str) -> str:
    """'Mar 2026' -> '2026-03-31'; 'TTM' kept as 'TTM'."""
    m = re.match(r"([A-Za-z]{3})\s+(\d{4})", label.strip())
    if not m:
        return label.strip()
    month, year = MONTHS[m.group(1)], int(m.group(2))
    end = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
    return end.strftime("%Y-%m-%d")


def parse_dump(path: Path) -> pd.DataFrame:
    text = path.read_text(encoding="utf-8")
    header = text.splitlines()[0]
    src = re.search(r"source:\s*(\S+)", header)
    acc = re.search(r"accessed\s*(\d{4}-\d{2}-\d{2})", header)
    cid = path.name.split("_")[0]
    rows = []
    for block in re.split(r"^## ", text, flags=re.M)[1:]:
        name, _, body = block.partition("\n")
        statement, ptype = SECTION_MAP[name.strip()]
        table = list(csv.reader(io.StringIO(body.strip())))
        periods = table[0][1:]
        for line in table[1:]:
            metric = line[0]
            for label, raw in zip(periods, line[1:], strict=False):
                val = to_number(raw)
                if val is None:
                    continue
                p_type = "half_year" if (statement == "bs" and label.startswith("Sep")) else ptype
                if label == "TTM":
                    p_type = "ttm"
                rows.append({"id": cid, "statement": statement, "metric": metric,
                             "period": period_to_date(label), "period_type": p_type, "value": val,
                             "source": src.group(1) if src else "screener.in",
                             "accessed": acc.group(1) if acc else ""})
    return pd.DataFrame(rows)


def parse_export(path: Path) -> pd.DataFrame:
    """Screener 'Data Sheet' export: blocks headed PROFIT & LOSS / Quarters / BALANCE SHEET / CASH FLOW."""
    raw = pd.read_excel(path, sheet_name="Data Sheet", header=None)
    cid = path.stem.split("_")[0]
    acc = path.stem.split("_")[-1]
    blocks = {"PROFIT & LOSS": ("pl", "annual"), "Quarters": ("pl", "quarterly"),
              "BALANCE SHEET": ("bs", "annual"), "CASH FLOW:": ("cf", "annual")}
    rows, current, dates = [], None, []
    for _, r in raw.iterrows():
        first = str(r.iloc[0]).strip() if pd.notna(r.iloc[0]) else ""
        if first in blocks:
            current = blocks[first]
            continue
        if first == "Report Date" and current:
            dates = [pd.Timestamp(d).strftime("%Y-%m-%d") if pd.notna(d) else None for d in r.iloc[1:]]
            continue
        if current and first and dates:
            for d, v in zip(dates, r.iloc[1:], strict=False):
                if d and pd.notna(v):
                    rows.append({"id": cid, "statement": current[0], "metric": first, "period": d,
                                 "period_type": current[1], "value": float(v),
                                 "source": "screener.in export", "accessed": acc})
    return pd.DataFrame(rows)


def latest_inputs() -> dict[str, Path]:
    found: dict[str, Path] = {}
    files = sorted((config.RAW_DIR / "screener").glob("*_screener_*.txt")) + \
        sorted(config.EXPORTS_DIR.glob("*_*.xlsx"))
    for f in files:
        cid = f.name.split("_")[0]
        if cid not in found or f.stem.split("_")[-1] > found[cid].stem.split("_")[-1]:
            found[cid] = f
    return found


def bs_check(long: pd.DataFrame) -> pd.DataFrame:
    bs = long[long.statement == "bs"].pivot_table(index=["id", "period"], columns="metric",
                                                  values="value", aggfunc="first")
    out = pd.DataFrame(index=bs.index)
    out["liabilities_sum"] = bs[BS_LIAB].sum(axis=1)
    out["assets_sum"] = bs[BS_ASSET].sum(axis=1)
    out["reported_total"] = bs["Total Liabilities"]
    out["gap_liab"] = out.liabilities_sum - out.reported_total
    out["gap_asset"] = out.assets_sum - out.reported_total
    # Screener rounds each line to Rs 1 crore, so up to 4 crore of rounding is tolerated
    out["passes"] = (out.gap_liab.abs() <= 4) & (out.gap_asset.abs() <= 4)
    return out.reset_index()


def run() -> dict:
    inputs = latest_inputs()
    if not inputs:
        return pending("fundamentals", "2.1-2.3", "no Screener dumps or exports in data/raw")
    frames = [parse_dump(p) if p.suffix == ".txt" else parse_export(p) for p in inputs.values()]
    long = pd.concat(frames, ignore_index=True)
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    long.to_csv(config.PROCESSED_DIR / "fundamentals_long.csv", index=False)
    for cid, g in long.groupby("id"):
        for ptype, name in (("annual", "annual"), ("quarterly", "quarterly")):
            sub = g[g.period_type.isin([ptype, "ttm", "half_year"] if ptype == "annual" else [ptype])]
            wide = sub.pivot_table(index=["statement", "metric"], columns="period", values="value",
                                   aggfunc="first", sort=False)
            wide.to_csv(config.PROCESSED_DIR / f"{name}_{cid}.csv")
    check = bs_check(long)
    check.to_csv(config.PROCESSED_DIR / "bs_check.csv", index=False)
    return ok("fundamentals", companies=sorted(inputs), rows=len(long),
              bs_periods=len(check), bs_failures=int((~check.passes).sum()))


if __name__ == "__main__":
    print(run())
