"""A6 Reliability guard (Guideline §6.6; Tracker step 5.8).

Blocks AI-generated text that states numbers not present in the facts it was given,
or that describes a change in the wrong direction. Every check is logged.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

NUM_RE = re.compile(r"(?<![\w.])[-−]?\d[\d,]*(?:\.\d+)?%?")
UP_WORDS = ("improved", "improving", "rose", "increased", "higher", "strengthened")
DOWN_WORDS = ("deteriorated", "deteriorating", "fell", "declined", "lower", "weakened", "stretched")


def _to_float(token: str) -> float:
    t = token.replace(",", "").replace("−", "-")
    pct = t.endswith("%")
    v = float(t.rstrip("%"))
    return v / 100.0 if pct else v


def _fact_values(facts: dict) -> list[float]:
    vals: list[float] = []

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)
        elif isinstance(x, bool):
            return
        elif isinstance(x, (int, float)):
            vals.append(float(x))

    walk(facts)
    return vals


def _matches(v: float, facts: list[float], tol: float) -> bool:
    for f in facts:
        for cand in (f, f * 100.0, f / 100.0):   # allow 0.12 <-> 12%
            if cand == 0 and v == 0:
                return True
            if cand != 0 and abs(v - cand) / abs(cand) <= tol:
                return True
    return False


@dataclass
class GuardReport:
    passed: bool
    numbers_checked: int
    unverified: list[str] = field(default_factory=list)
    direction_issues: list[str] = field(default_factory=list)


def check_numbers(text: str, facts: dict, tol: float = 0.005, ignore_small_ints: bool = True) -> GuardReport:
    """Every number in `text` must match a value in `facts` within relative tolerance `tol`.

    Small integers 0-10 (counts, list markers) are ignored when `ignore_small_ints` is True.
    """
    fvals = _fact_values(facts)
    unverified: list[str] = []
    checked = 0
    for tok in NUM_RE.findall(text):
        try:
            v = _to_float(tok)
        except ValueError:
            continue
        if ignore_small_ints and not tok.endswith("%") and float(v).is_integer() and 0 <= v <= 10:
            continue
        if 1900 <= v <= 2100 and float(v).is_integer():   # years
            continue
        checked += 1
        if not _matches(v, fvals, tol):
            unverified.append(tok)
    return GuardReport(passed=not unverified, numbers_checked=checked, unverified=unverified)


def check_direction(sentence: str, delta: float) -> bool:
    """True if directional words in `sentence` agree with the sign of `delta` (risk-neutral metric)."""
    s = sentence.lower()
    says_up = any(w in s for w in UP_WORDS)
    says_down = any(w in s for w in DOWN_WORDS)
    if says_up and not says_down:
        return delta > 0
    if says_down and not says_up:
        return delta < 0
    return True
