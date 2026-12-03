"""A6 Reliability guard (Guideline §6.6; Tracker step 5.8; prompt P17).

Blocks AI-generated text that states numbers not present in the facts it was given,
or that describes a change in the wrong direction, and measures agreement between two
independent runs. Every check is appended to data/processed/ai_reliability_log.csv with a
pending analyst sign-off.

Checks
  numeric      every number in the text matches a fact within +/-0.5% (fractions <-> %, units in
               strings such as "3.0x" are read too); years and small counts are ignored
  direction    a sentence that names one tracked metric and a direction word must agree with
               the sign of that metric's change in the facts
  dual run     two runs of the same prompt agree on the structured fields (labels, IDs, sets)
"""
from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .llm import redact

NUM_RE = re.compile(r"(?<![\w.])[-−]?\d[\d,]*(?:\.\d+)?%?")
# value-direction words only; evaluative words ("deteriorated", "stretched") are left to the analyst
UP_WORDS = ("rose", "increased", "higher", "grew", "climbed", "jumped", "up from")
DOWN_WORDS = ("fell", "declined", "lower", "dropped", "decreased", "shrank", "down from")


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
        elif isinstance(x, str):          # thresholds such as "<= 3.0x" or "Over 180 days <= 20%"
            for tok in NUM_RE.findall(x):
                try:
                    vals.append(_to_float(tok))
                except ValueError:
                    pass

    walk(facts)
    return vals


def _matches(v: float, facts: list[float], tol: float, is_pct: bool = False) -> bool:
    """`v` is already a fraction when the token carried a % sign. A percentage may match a fact
    stored as a fraction (0.42) or as a percent figure (42); a plain number must match as stated.
    (An earlier version also tried fact x 100 for plain numbers, which let 9,999 match a score of 100.)"""
    for f in facts:
        cands = (f, f / 100.0) if is_pct else (f,)
        for cand in cands:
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
        if not _matches(v, fvals, tol, tok.endswith("%")):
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


# ------------------------------------------------------------------ direction rules for memos

def sentences(text: str) -> list[str]:
    return [x.strip() for x in re.split(r"(?<=[.;!?])\s+", text) if x.strip()]


def check_directions(text: str, rules: dict[str, tuple[tuple[str, ...], float]]) -> list[str]:
    """`rules` maps a metric label to (keywords, delta). A sentence naming exactly one tracked
    metric and a direction word must agree with the sign of delta. Returns the failing sentences."""
    issues = []
    for snt in sentences(text):
        low = snt.lower()
        named = [m for m, (kws, _) in rules.items() if any(k in low for k in kws)]
        if len(named) != 1:
            continue
        delta = rules[named[0]][1]
        if delta is None or delta == 0:
            continue
        if not check_direction(snt, delta):
            issues.append(f"{named[0]}: {snt}")
    return issues


def jaccard(a, b) -> float:
    a, b = set(a), set(b)
    return 1.0 if not a and not b else len(a & b) / len(a | b)


def dual_run_agreement(fields_a: dict, fields_b: dict) -> tuple[float, dict]:
    """Mean agreement over structured fields: exact match for scalars, Jaccard for sets/lists."""
    detail = {}
    for k in fields_a:
        va, vb = fields_a[k], fields_b.get(k)
        detail[k] = jaccard(va, vb) if isinstance(va, (list, set, tuple)) else float(va == vb)
    return (sum(detail.values()) / len(detail) if detail else 1.0), detail


LOG_FIELDS = ["ts", "module", "output_id", "prompt", "model_route", "check", "result", "metric", "detail",
              "analyst_signoff"]


def log(path, rows: list[dict]) -> None:
    """Append reliability-check rows (creates the file with a header)."""
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=LOG_FIELDS)
        if new:
            w.writeheader()
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for r in rows:
            w.writerow({"ts": ts, "analyst_signoff": "pending",
                        **{k: redact(r.get(k, "")) for k in LOG_FIELDS if k != "ts"}})
