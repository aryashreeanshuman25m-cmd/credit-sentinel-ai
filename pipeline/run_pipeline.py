"""Pipeline entry point used by the GitHub Actions workflows and for local runs.

Usage:
    python -m pipeline.run_pipeline --mode daily      # market data + scoring + alerts
    python -m pipeline.run_pipeline --mode weekly     # events, ratings, text flags + scoring
    python -m pipeline.run_pipeline --mode results    # fundamentals and full recompute
    python -m pipeline.run_pipeline --mode full       # everything
    python -m pipeline.run_pipeline --mode daily --skip market   # e.g. offline test

Every stage returns a status dict; the run appends them to data/processed/refresh_log.csv
and writes data/processed/freshness.json for the dashboard's freshness badge.
A stage that raises is logged as "error" and the run continues, so one broken source
never blocks the rest of the refresh. The process exits non-zero only if every stage errors.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

import pandas as pd

from . import (
    ai_extract,
    ai_memo,
    ai_textflags,
    alerts,
    anomaly,
    backtest,
    calibration,
    clean,
    config,
    disclosure,
    forensic,
    indicators,
    ingest_events,
    ingest_market,
    ingest_screener,
    llm,
    ratios,
    reliability,
    score_stage,
    snapshot,
)

STAGES = {
    "market": ingest_market.run,
    "fundamentals": ingest_screener.run,
    "events": ingest_events.run,
    "extract": ai_extract.run,
    "clean": clean.run,
    "ratios": ratios.run,
    "forensic": forensic.run,
    "disclosure": disclosure.run,
    "anomaly": anomaly.run,
    "textflags": ai_textflags.run,
    "indicators": indicators.run,
    "score": score_stage.run,
    "backtest": backtest.run,
    "calibration": calibration.run,
    "narrative": ai_memo.run,
    "reliability": reliability.run,
    "alerts": alerts.run,
    "snapshot": snapshot.run,
}

MODES = {
    "daily": ["market", "indicators", "score", "narrative", "reliability", "alerts"],
    "weekly": ["events", "textflags", "indicators", "score", "narrative", "reliability", "alerts", "snapshot"],
    "results": ["fundamentals", "extract", "clean", "ratios", "forensic", "disclosure", "anomaly", "textflags",
                "indicators", "score", "backtest", "calibration", "narrative", "reliability", "alerts", "snapshot"],
}
MODES["full"] = list(dict.fromkeys(MODES["results"] + MODES["weekly"] + MODES["daily"]))


LOG_COLUMNS = ["run_ts", "mode", "stage", "status", "note", "error", "as_of", "detail"]


def append_log(path, results: list[dict], mode: str, ts: str) -> None:
    """Append to the refresh log with a fixed column set (stage-specific fields go to `detail`).

    Earlier versions appended each run's own columns, which left ragged rows that pandas could
    not read; the old file is read leniently once and rewritten in the fixed layout."""
    new = []
    for r in results:
        extra = {k: v for k, v in r.items() if k not in LOG_COLUMNS and k not in ("ts",)}
        new.append({"run_ts": ts, "mode": mode, "stage": r.get("stage"), "status": r.get("status"),
                    "note": llm.redact(r.get("note", "")), "error": llm.redact(r.get("error", "")),
                    "as_of": r.get("as_of", ""),
                    "detail": llm.redact(json.dumps(extra, default=str)) if extra else ""})
    old = pd.DataFrame(columns=LOG_COLUMNS)
    if path.exists():
        try:
            old = pd.read_csv(path, engine="python", on_bad_lines="skip")
            old = old[[c for c in LOG_COLUMNS if c in old.columns]]
        except Exception:  # noqa: BLE001 - a corrupt log must never stop a refresh
            old = pd.DataFrame(columns=LOG_COLUMNS)
    out = pd.concat([old, pd.DataFrame(new)], ignore_index=True).reindex(columns=LOG_COLUMNS)
    out.tail(2000).to_csv(path, index=False)


def run(mode: str, skip: list[str] | None = None) -> list[dict]:
    config.ensure_dirs()
    results = []
    for name in MODES[mode]:
        if skip and name in skip:
            results.append({"stage": name, "status": "skipped"})
            continue
        try:
            results.append(STAGES[name]())
        except Exception as exc:  # noqa: BLE001 - isolate stage failures
            results.append({"stage": name, "status": "error", "error": llm.redact(f"{type(exc).__name__}: {exc}")})
    ts = datetime.now(timezone.utc).isoformat()
    log_path = config.PROCESSED_DIR / "refresh_log.csv"
    append_log(log_path, results, mode, ts)
    fresh_path = config.PROCESSED_DIR / "freshness.json"
    fresh = json.loads(fresh_path.read_text()) if fresh_path.exists() else {}
    fresh[f"last_{mode}_run"] = ts
    for r in results:
        if r.get("status") == "ok":
            fresh[f"{r['stage']}_ok"] = ts
            if r.get("as_of"):
                fresh[f"{r['stage']}_as_of"] = r["as_of"]
    fresh_path.write_text(json.dumps(fresh, indent=2))
    return results


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Credit Sentinel AI refresh pipeline")
    ap.add_argument("--mode", choices=sorted(MODES), default="daily")
    ap.add_argument("--skip", nargs="*", default=[])
    args = ap.parse_args(argv)
    results = run(args.mode, args.skip)
    for r in results:
        print(f"{r['stage']:<13} {r['status']:<8} {r.get('note') or r.get('error') or ''}")
    ran = [r for r in results if r["status"] != "skipped"]
    return 1 if ran and all(r["status"] == "error" for r in ran) else 0


if __name__ == "__main__":
    sys.exit(main())
