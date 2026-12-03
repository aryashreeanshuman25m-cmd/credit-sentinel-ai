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
    clean,
    config,
    disclosure,
    forensic,
    ingest_events,
    ingest_market,
    ingest_screener,
    ratios,
    score_stage,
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
    "score": score_stage.run,
    "narrative": ai_memo.run,
    "alerts": alerts.run,
}

MODES = {
    "daily": ["market", "score", "narrative", "alerts"],
    "weekly": ["events", "textflags", "score", "narrative", "alerts"],
    "results": ["fundamentals", "extract", "clean", "ratios", "forensic", "disclosure", "anomaly", "score", "narrative",
                "alerts"],
}
MODES["full"] = list(dict.fromkeys(MODES["results"] + MODES["weekly"] + MODES["daily"]))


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
            results.append({"stage": name, "status": "error", "error": f"{type(exc).__name__}: {exc}"})
    ts = datetime.now(timezone.utc).isoformat()
    log = pd.DataFrame([{**r, "mode": mode, "run_ts": ts} for r in results])
    log_path = config.PROCESSED_DIR / "refresh_log.csv"
    log.to_csv(log_path, mode="a", header=not log_path.exists(), index=False)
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
