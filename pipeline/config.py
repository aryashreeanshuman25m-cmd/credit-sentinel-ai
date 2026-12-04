"""Configuration and path helpers shared by every pipeline stage."""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
EXPORTS_DIR = RAW_DIR / "exports"
PROCESSED_DIR = DATA_DIR / "processed"
HISTORY_DIR = DATA_DIR / "history"
PROMPTS_DIR = ROOT / "prompts"


@lru_cache(maxsize=None)
def load(name: str) -> dict:
    """Load config/<name>.yaml as a dict (cached)."""
    path = CONFIG_DIR / f"{name}.yaml"
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def universe() -> dict:
    return load("universe")


def anchors() -> dict:
    return load("anchors")


def weights() -> dict:
    return load("weights")


def covenants() -> dict:
    return load("covenants")


def refresh() -> dict:
    return load("refresh")


def company_ids() -> list[str]:
    return [c["id"] for c in universe()["companies"]]


def indicator_specs() -> dict[str, dict]:
    """Flat map indicator code -> spec, with its pillar code added."""
    out: dict[str, dict] = {}
    for pillar, block in anchors()["pillars"].items():
        for code, spec in block["indicators"].items():
            out[code] = {**spec, "pillar": pillar}
    return out


IST = ZoneInfo("Asia/Kolkata")


def today_ist() -> str:
    """Business date in India (ISO). GitHub runners use UTC, so a 03:30 IST run would otherwise be
    stamped with the previous day; all dated outputs (as_of, history snapshots) use this instead."""
    return datetime.now(IST).date().isoformat()


def ensure_dirs() -> None:
    for d in (RAW_DIR, EXPORTS_DIR, PROCESSED_DIR, HISTORY_DIR):
        d.mkdir(parents=True, exist_ok=True)
