"""Helpers for pipeline stages that are scheduled but not yet implemented.

A pending stage returns status "pending" instead of failing, so the scheduled
workflows run green from day one and the refresh log shows what is still to build.
"""
from __future__ import annotations

from datetime import datetime, timezone


def pending(stage: str, step: str, note: str = "") -> dict:
    return {"stage": stage, "status": "pending", "tracker_step": step, "note": note,
            "ts": datetime.now(timezone.utc).isoformat()}


def ok(stage: str, **extra) -> dict:
    return {"stage": stage, "status": "ok", "ts": datetime.now(timezone.utc).isoformat(), **extra}
