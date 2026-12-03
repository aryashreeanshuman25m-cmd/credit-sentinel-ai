"""A1 extraction agent (Tracker step 5.1; production prompt P13).

Reads an auditor's report (with its CARO 2020 annexure) and returns a fixed JSON record that
feeds FR5 (related-party intensity), FR7 (audit and disclosure signal) and knock-outs KO1/KO5.

Design: the LLM only *transcribes*. It copies amounts exactly as printed with the printed unit;
all arithmetic (unit conversion, summing related-party categories) and all classification rules
(is a KAM credit-relevant? is a paragraph an Emphasis of Matter or an Other Matter?) run here in
deterministic Python, where they can be unit-tested. A period guard rejects a record whose
financial year does not match the one requested.

Inputs   PDFs or HTML text placed in data/raw/docs/<ID>_<FY>_auditor_report.(pdf|txt)
         data/raw/ai/a1_runs.jsonl          stored LLM outputs (runs R1, A, B)
         data/raw/disclosure_register_fy26.csv  reference values (human verification pending)
Outputs  data/processed/extraction_results.csv  normalised record per run x company
         data/processed/a1_accuracy.csv         30-field sample: field-level outcome
         data/processed/a1_summary.csv          accuracy, schema compliance, dual-run agreement
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from . import config, llm
from ._stage import ok, pending

AI_DIR = config.RAW_DIR / "ai"
DOCS_DIR = config.RAW_DIR / "docs"
EXPECTED_FY_END = "2026-03-31"
NUM_TOL = 0.005
SAMPLE_FIELDS = ["opinion", "eom_present", "kam_credit_asset", "loans_related_cr", "guarantees_related_cr",
                 "audit_trail_exception"]
CREDIT_KAM = re.compile(r"receivable|contract asset|unbilled|recoverab|loans? (and|&) investments?|"
                        r"investments? in subsidiar", re.I)
UNIT = {"lakh": 0.01, "lac": 0.01, "crore": 1.0, "million": 0.1, "thousand": 0.0001}
KEYWORDS = ["independent auditor", "emphasis of matter", "key audit matter", "caro", "clause (iii)",
            "guarantee", "audit trail", "edit log"]


# ---------------------------------------------------------------- document reading

def read_pages(path: Path) -> list[str]:
    """Text of each page; pdfplumber when installed, pypdf otherwise, plain text for .txt/.html."""
    if path.suffix.lower() != ".pdf":
        return [path.read_text(encoding="utf-8", errors="ignore")]
    try:
        import pdfplumber

        with pdfplumber.open(path) as pdf:
            return [p.extract_text() or "" for p in pdf.pages]
    except ImportError:
        from pypdf import PdfReader

        return [p.extract_text() or "" for p in PdfReader(str(path)).pages]


def relevant_pages(pages: list[str], max_chars: int = 60000) -> str:
    """Keep pages that mention an auditor-report keyword, tagged with page numbers for citation."""
    keep = [f"[page {i + 1}]\n{t}" for i, t in enumerate(pages) if any(k in t.lower() for k in KEYWORDS)]
    return "\n\n".join(keep)[:max_chars]


# ---------------------------------------------------------------- normalisation (deterministic)

def unit_factor(unit: str | None) -> float | None:
    if not unit:
        return None
    u = unit.lower()
    for k, f in UNIT.items():
        if k in u:
            return f
    return None


def parse_amount(x) -> float | None:
    """'67,243.75' -> 67243.75; '-' or '' -> 0.0; None -> None."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "")
    if s in {"-", "–", "—", "", "nil", "Nil"}:
        return 0.0
    m = re.search(r"-?\d+(\.\d+)?", s)
    return float(m.group(0)) if m else None


def related_total(block: dict | None) -> float | None:
    """Sum of related-party categories in crore. Excludes 'others' (CARO 'Others' are not related parties)."""
    if not block:
        return None
    f = unit_factor(block.get("unit_as_printed") or block.get("unit"))
    keys = ["subsidiaries", "joint_ventures", "joint_ventures_or_jointly_controlled", "associates",
            "other_related_parties"]
    vals = [parse_amount(block.get(k)) for k in keys if k in block]
    vals = [v for v in vals if v is not None]
    if not vals:
        return 0.0
    if f is None:
        return None
    return round(sum(vals) * f, 4)


def eom_present(topics: list[str], guarded: bool = True) -> bool:
    """An 'Other Matter' paragraph is not an Emphasis of Matter (SA 706); the guard removes it."""
    t = topics or []
    if guarded:
        t = [x for x in t if not re.match(r"\s*other matter", x, re.I)]
    return len(t) > 0


def normalise(rec: dict, guarded: bool = True) -> dict:
    fy = rec.get("fy_end_of_report")
    period_ok = fy is None or fy == EXPECTED_FY_END
    return {
        "run": rec.get("run"), "prompt": rec.get("prompt"), "id": rec["id"],
        "format_ok": bool(rec.get("format_ok", True)),
        "fy_end_of_report": fy, "period_ok": period_ok,
        "report_date": rec.get("report_date"),
        "auditor": rec.get("auditor_firm"),
        "opinion": (rec.get("opinion") or "").lower() or None,
        "eom_present": eom_present(rec.get("emphasis_of_matter_topics", []), guarded),
        "eom_topics": " | ".join(rec.get("emphasis_of_matter_topics", []) or []),
        "kam_credit_asset": any(CREDIT_KAM.search(k) for k in rec.get("key_audit_matters", []) or []),
        "loans_related_cr": related_total(rec.get("loans_outstanding_related")),
        "guarantees_related_cr": related_total(rec.get("guarantees_outstanding_related")),
        "audit_trail_exception": bool(rec.get("audit_trail_exception")),
    }


def load_runs(path: Path | None = None) -> list[dict]:
    path = path or AI_DIR / "a1_runs.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def reference() -> pd.DataFrame:
    reg = pd.read_csv(config.RAW_DIR / "disclosure_register_fy26.csv")
    piv = reg.pivot_table(index="id", columns="field", values="value", aggfunc="first")
    ref = pd.DataFrame(index=piv.index)
    ref["opinion"] = piv["opinion"].str.lower()
    ref["eom_present"] = piv["emphasis_of_matter"].str.lower().ne("none")
    ref["kam_credit_asset"] = piv["kam_credit_asset_quality"].str.lower().eq("yes")
    ref["loans_related_cr"] = pd.to_numeric(piv["caro_iii_loans_related_outstanding"])
    ref["guarantees_related_cr"] = pd.to_numeric(piv["caro_iii_guarantees_related_outstanding"])
    ref["audit_trail_exception"] = piv["audit_trail_exception"].str.lower().eq("yes")
    ref["human_verified"] = reg.groupby("id")["human_verified"].first()
    return ref


def _same(a, b) -> bool:
    if isinstance(b, (int, float)) and not isinstance(b, bool):
        if a is None or pd.isna(a):
            return False
        return abs(float(a) - float(b)) <= max(NUM_TOL * abs(float(b)), 0.01)
    return a == b


def evaluate(runs: list[dict]) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ref = reference()
    norm = pd.DataFrame([normalise(r) for r in runs])
    raw = pd.DataFrame([normalise(r, guarded=False) for r in runs])
    rows = []
    for (_, n), (_, r) in zip(norm.iterrows(), raw.iterrows(), strict=True):
        for f in SAMPLE_FIELDS:
            exp = ref.loc[n["id"], f]
            exp = exp.item() if hasattr(exp, "item") else exp
            got_guarded, got_raw = n[f], r[f]
            if not n["period_ok"]:
                outcome = "rejected: wrong period"
            else:
                outcome = "correct" if _same(got_guarded, exp) else "wrong"
            rows.append({"run": n["run"], "prompt": n["prompt"], "id": n["id"], "field": f,
                         "reference": exp, "extracted_raw": got_raw, "extracted_guarded": got_guarded,
                         "raw_correct": bool(n["period_ok"]) and _same(got_raw, exp),
                         "outcome": outcome, "reference_human_verified": ref.loc[n["id"], "human_verified"]})
    acc = pd.DataFrame(rows)
    summ = []
    for run, g in acc.groupby("run", sort=False):
        acc_set = g[g["outcome"] != "rejected: wrong period"]
        nr = norm[norm["run"] == run]
        summ.append({"run": run, "prompt": g["prompt"].iloc[0], "fields": len(g),
                     "fields_accepted": len(acc_set),
                     "rejected_by_period_guard": int((g["outcome"] == "rejected: wrong period").sum()),
                     "raw_llm_accuracy_accepted": round(acc_set["raw_correct"].mean(), 4),
                     "guarded_accuracy_accepted": round((acc_set["outcome"] == "correct").mean(), 4),
                     "guarded_accuracy_all30": round((g["outcome"] == "correct").mean(), 4),
                     "schema_compliance": round(nr["format_ok"].mean(), 4)})
    a = norm[norm["run"] == "A"].set_index("id")
    b = norm[norm["run"] == "B"].set_index("id")
    if len(a) and len(b):
        cmp = [(cid, f, _same(a.loc[cid, f], b.loc[cid, f]) if isinstance(b.loc[cid, f], float)
                else a.loc[cid, f] == b.loc[cid, f]) for cid in a.index for f in SAMPLE_FIELDS]
        agree = sum(x[2] for x in cmp) / len(cmp)
        summ.append({"run": "A vs B", "prompt": "P13 v1.1", "fields": len(cmp),
                     "dual_run_agreement": round(agree, 4),
                     "disagreements": "; ".join(f"{c}.{f}" for c, f, s in cmp if not s)})
    return norm, acc, pd.DataFrame(summ)


# ---------------------------------------------------------------- live path (GitHub Actions)

def extract_document(path: Path, cid: str, run_id: str) -> dict:
    """Run P13 on one document. Requires an API key; returns the raw record plus page-tagged context."""
    text = (config.PROMPTS_DIR / "P13_disclosure_extractor.md").read_text(encoding="utf-8")
    system, user = text.split("## User", 1)
    context = relevant_pages(read_pages(path))
    reply = llm.complete(system.replace("## System", "").strip(),
                         user.replace("{document}", context).strip(), max_tokens=2000, temperature=0.0)
    m = re.search(r"\{.*\}", reply, re.S)
    rec = json.loads(m.group(0)) if m else {}
    rec.update({"run": run_id, "prompt": "P13 v1.2", "id": cid, "format_ok": bool(m)})
    return rec


def run() -> dict:
    if not (AI_DIR / "a1_runs.jsonl").exists():
        return pending("extract", "5.1", "no stored runs")
    note = "stored runs evaluated"
    docs = sorted(DOCS_DIR.glob("*_auditor_report.*")) if DOCS_DIR.exists() else []
    if docs and llm.available():
        live = [extract_document(p, p.name.split("_")[0], rid) for p in docs for rid in ("live-A", "live-B")]
        with (AI_DIR / "a1_runs_live.jsonl").open("a", encoding="utf-8") as fh:
            for r in live:
                fh.write(json.dumps(r) + "\n")
        note = f"LLM extracted {len(docs)} documents twice"
    norm, acc, summ = evaluate(load_runs())
    norm.to_csv(config.PROCESSED_DIR / "extraction_results.csv", index=False)
    acc.to_csv(config.PROCESSED_DIR / "a1_accuracy.csv", index=False)
    summ.to_csv(config.PROCESSED_DIR / "a1_summary.csv", index=False)
    return ok("extract", records=len(norm), note=note)


if __name__ == "__main__":  # pragma: no cover
    print(run())
