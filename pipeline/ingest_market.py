"""Daily market data ingestion (Tracker step 2.4; daily workflow).

Downloads ~3 years of daily prices for the universe and the Nifty Infra index from
Yahoo Finance and writes data/raw/prices.csv (long format). On failure it retries,
then keeps the last good file so the dashboard can show a stale badge instead of breaking.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import pandas as pd

from . import config

OUT = config.RAW_DIR / "prices.csv"


def tickers() -> dict[str, str]:
    u = config.universe()
    out = {c["id"]: c["yahoo_ticker"] for c in u["companies"]}
    out["NIFTY_INFRA"] = u["benchmark_index"]["yahoo_ticker"]
    return out


def fetch(period: str = "3y") -> pd.DataFrame:
    import yfinance as yf  # lazy import: only needed in scheduled runs

    frames = []
    for cid, tkr in tickers().items():
        hist = yf.Ticker(tkr).history(period=period, interval="1d", auto_adjust=True)
        if hist.empty:
            raise RuntimeError(f"no data returned for {tkr}")
        df = hist.reset_index()[["Date", "Close", "Volume"]]
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.date
        df = df.dropna(subset=["Close"])          # Yahoo can return a blank close for the live day
        df.insert(0, "id", cid)
        frames.append(df.rename(columns={"Date": "date", "Close": "close", "Volume": "volume"}))
    return pd.concat(frames, ignore_index=True)


def run() -> dict:
    """Fetch with retries; return a status dict for the refresh log."""
    config.ensure_dirs()
    rcfg = config.refresh()["retries"]
    last_err = None
    for attempt in range(1, rcfg["attempts"] + 1):
        try:
            df = fetch()
            df.to_csv(OUT, index=False)
            return {"stage": "market", "status": "ok", "rows": len(df),
                    "as_of": str(df["date"].max()), "ts": datetime.now(timezone.utc).isoformat()}
        except Exception as exc:  # noqa: BLE001 - any source failure should fall back
            last_err = exc
            time.sleep(rcfg["backoff_seconds"] * attempt)
    status = "stale" if OUT.exists() else "failed"
    return {"stage": "market", "status": status, "error": str(last_err),
            "ts": datetime.now(timezone.utc).isoformat()}


if __name__ == "__main__":
    print(run())
