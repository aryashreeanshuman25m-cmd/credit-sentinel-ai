"""A2 text red-flag NLP (Tracker step 5.2; production prompt P12).

Classifies credit-relevant statements from rating rationales, auditor reports and
announcements into a nine-way taxonomy with a polarity, then aggregates them per company.

Two classifiers run side by side:
  LLM      prompts/P12_red_flag_classifier.md, called twice (dual run) through pipeline/llm.py
  Lexicon  the deterministic keyword rules below (no API key needed)
Where the two disagree the statement goes to the analyst review queue (lexicon cross-check).

Corpus   data/raw/ai/a2_statements_gold.csv   statements (paraphrased, <= 20 words) + analyst gold labels
         data/raw/ai/a2_llm_runs.csv          stored LLM runs (run A, run B, ...)
Outputs  data/processed/text_flags.csv        statement level: gold, LLM A/B, lexicon, review flag
         data/processed/textflags_eval.csv    accuracy, macro-F1, red-flag precision/recall, dual-run agreement
         data/processed/textflags_company.csv per company: red flags by category, tone, governance signal

Statements are stored as paraphrases with the source URL, never as copied text.
"""
from __future__ import annotations

import json
import re

import pandas as pd

from . import config, llm
from ._stage import ok, pending

AI_DIR = config.RAW_DIR / "ai"
CATS = ["LIQ", "DSV", "WCR", "LEV", "GOV", "EXE", "GRP", "PRO", "OTH"]
CAT_NAMES = {"LIQ": "Liquidity and refinancing", "DSV": "Debt-servicing delay or default",
             "WCR": "Receivables and working capital", "LEV": "Leverage and coverage",
             "GOV": "Governance, legal and regulatory", "EXE": "Execution and order book",
             "GRP": "Group, SPV and related-party exposure", "PRO": "Profitability",
             "OTH": "Industry or macro context"}
# tie-break order: the more specific, more severe category wins
PRIORITY = ["DSV", "GOV", "LIQ", "WCR", "LEV", "PRO", "GRP", "EXE", "OTH"]

LEXICON = {
    "DSV": ["delay in debt", "delayed debt", "debt servicing", "debt payments", "overdue", "default",
            "timely interest", "put option"],
    "GOV": ["non-performer", "debar", "show-cause", "show cause", "cbi", "investigation", "chargesheet",
            "court", "exclusion", "monitoring information", "surveillance fee", "not cooperat", "regulator",
            "barring"],
    "LIQ": ["liquidity", "cash balance", "free cash", "cash, bank", "unencumbered", "refinanc",
            "repayments", "cash loss", "mutual fund"],
    "WCR": ["gross current asset", "gca", "current assets stood", "receivable", "working capital",
            "working-capital", "debtor"],
    "LEV": ["debt/pbildt", "debt-to-pbildt", "debt to pbildt", "gearing", "leverage", "interest coverage",
            "interest cover", "tol/tnw", "capital structure", "debt coverage", "cut debt"],
    "PRO": ["margin", "profitability"],
    "GRP": ["group", "promoter", "parent", "spv", "ham ", "bot", "toll", "invit", "asset sale", "sale of",
            "monetis", "guarantee", "sponsor", "concessionaire", "road assets"],
    "EXE": ["order book", "order inflow", "visibility", "execution", "operating income", "revenue",
            "completion", "market position", "experience", "track record", "concentration", "slippage",
            "rectification", "executable"],
    "OTH": ["government focus", "sector", "industry", "competition", "cyclical", "infrastructure projects"],
}
NEG = ["fell", "fall", "decline", "dropped", "weak", "stretched", "strain", "delay", "overdue", "slow",
       "slippage", "suspended", "loss", "risk", "constraint", "concentration", "reliance", "barring",
       "non-performer", "not provided", "not paid", "limiting", "weigh", "below", "negative", "downgrade",
       "worsened", "not executable", "cancelled", "pressure", "must infuse", "tying up", "moderate",
       "falls on", "high at", "stayed high", "moderated", "above"]
POS = ["strong", "improved", "supports", "support", "solid", "comfortable", "adequate", "healthy",
       "diversif", "flexibility", "established", "reduce", "cut debt", "steady", "grew", "lifted",
       "proven"]
NEU = ["will keep tracking", "requires", "monitorable", "expected to dominate"]
UP = ["rose", "climbed", "increased", "rising", "higher", "stretched to", "up from"]
DOWN = ["fell", "dropped", "declined", "lower", "reduced", "cut"]
RISK_UP_METRICS = ["debt", "gearing", "leverage", "gca", "current asset", "working capital", "receivable",
                   "days", "tol/tnw", "overdue", "net working capital"]
GOOD_METRICS = ["margin", "coverage", "revenue", "income", "liquidity", "order book", "cash", "profitability"]


def _first(t: str, words: list[str]) -> int:
    pos = [t.find(w) for w in words if w in t]
    return min(pos) if pos else 10**6


def lexicon_classify(text: str) -> tuple[str, str]:
    """Deterministic baseline: keyword hits pick the category, cue words pick the polarity."""
    t = text.lower()
    hits = {c: sum(t.count(k) for k in kws) for c, kws in LEXICON.items()}
    best = max(hits.values())
    cat = "OTH" if best == 0 else next(c for c in PRIORITY if hits[c] == best)
    if any(k in t for k in NEU) and not any(w in t for w in ("fell", "rose", "weak")):
        return cat, "neu"
    neg = sum(t.count(w) for w in NEG)
    pos = sum(t.count(w) for w in POS)
    moved_up = any(w in t for w in UP)
    moved_down = any(w in t for w in DOWN)
    # the metric named first governs the direction of "rose" / "fell"
    risk_metric = _first(t, RISK_UP_METRICS) < _first(t, GOOD_METRICS)
    if moved_up:
        neg, pos = (neg + 1, pos) if risk_metric else (neg, pos + 1)
    if moved_down:
        neg, pos = (neg, pos + 1) if risk_metric else (neg + 1, pos)
    if neg == pos:
        return cat, "neg" if cat in ("DSV", "GOV") else ("pos" if pos else "neu")
    return cat, "neg" if neg > pos else "pos"


# ---------------------------------------------------------------- LLM path

def _prompt() -> str:
    return (config.PROMPTS_DIR / "P12_red_flag_classifier.md").read_text(encoding="utf-8")


def llm_classify(rows: pd.DataFrame, run_id: str) -> pd.DataFrame:
    """Classify statements with the production prompt; returns sid, cat, pol. Needs an API key."""
    text = _prompt()
    system, user = text.split("## User", 1)
    stm = " || ".join(f"{r.sid}: {r.statement}" for r in rows.itertuples())
    reply = llm.complete(system.replace("## System", "").strip(),
                         user.replace("{statements}", stm).strip(), max_tokens=4000, temperature=0.0)
    m = re.search(r"\[.*\]", reply, re.S)
    data = json.loads(m.group(0)) if m else []
    out = pd.DataFrame(data)
    out["run"] = run_id
    return out


# ---------------------------------------------------------------- evaluation

def _prf(y_true: pd.Series, y_pred: pd.Series, positive) -> tuple[float, float, float]:
    tp = int(((y_pred == positive) & (y_true == positive)).sum())
    fp = int(((y_pred == positive) & (y_true != positive)).sum())
    fn = int(((y_pred != positive) & (y_true == positive)).sum())
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def macro_f1(y_true: pd.Series, y_pred: pd.Series) -> float:
    labels = sorted(set(y_true))
    return sum(_prf(y_true, y_pred, c)[2] for c in labels) / len(labels)


def kappa(a: pd.Series, b: pd.Series) -> float:
    po = (a == b).mean()
    labels = set(a) | set(b)
    pe = sum((a == c).mean() * (b == c).mean() for c in labels)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def evaluate(df: pd.DataFrame, runs: list[str]) -> pd.DataFrame:
    rows = []
    systems = [(f"LLM run {r}", f"cat_{r}", f"pol_{r}") for r in runs] + [("Lexicon", "cat_lex", "pol_lex")]
    for name, c, p in systems:
        rp, rr, rf = _prf(df["gold_polarity"], df[p], "neg")
        rows.append({"system": name, "n": len(df),
                     "category_accuracy": round((df[c] == df["gold_category"]).mean(), 4),
                     "category_macro_f1": round(macro_f1(df["gold_category"], df[c]), 4),
                     "polarity_accuracy": round((df[p] == df["gold_polarity"]).mean(), 4),
                     "red_flag_precision": round(rp, 4), "red_flag_recall": round(rr, 4),
                     "red_flag_f1": round(rf, 4),
                     "exact_match": round(((df[c] == df["gold_category"]) & (df[p] == df["gold_polarity"])).mean(), 4)})
    if len(runs) >= 2:
        a, b = runs[0], runs[1]
        both = (df[f"cat_{a}"] == df[f"cat_{b}"]) & (df[f"pol_{a}"] == df[f"pol_{b}"])
        rows.append({"system": f"Dual-run agreement {a} vs {b}", "n": len(df),
                     "category_accuracy": round((df[f"cat_{a}"] == df[f"cat_{b}"]).mean(), 4),
                     "category_macro_f1": round(kappa(df[f"cat_{a}"], df[f"cat_{b}"]), 4),
                     "polarity_accuracy": round((df[f"pol_{a}"] == df[f"pol_{b}"]).mean(), 4),
                     "exact_match": round(both.mean(), 4),
                     "note": "category_macro_f1 column holds Cohen's kappa for the agreement row"})
    return pd.DataFrame(rows)


def company_signals(df: pd.DataFrame, label_cat: str, label_pol: str) -> pd.DataFrame:
    rows = []
    for cid, g in df.groupby("id"):
        neg = g[g[label_pol] == "neg"]
        pos = g[g[label_pol] == "pos"]
        tone = (len(pos) - len(neg)) / max(len(pos) + len(neg), 1)
        gov = neg[neg[label_cat] == "GOV"]
        rows.append({"id": cid, "documents": g["doc_id"].nunique(), "latest_document": g["date"].max(),
                     "statements": len(g), "red_flags": len(neg), "tone": round(tone, 3),
                     **{f"neg_{c}": int((neg[label_cat] == c).sum()) for c in CATS},
                     "governance_red_flags": len(gov),
                     "governance_evidence": " | ".join(gov["sid"])})
    return pd.DataFrame(rows)


def build() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    gold = pd.read_csv(AI_DIR / "a2_statements_gold.csv")
    runs_path = AI_DIR / "a2_llm_runs.csv"
    runs = pd.read_csv(runs_path) if runs_path.exists() else pd.DataFrame(columns=["run", "sid", "cat", "pol"])
    df = gold.copy()
    run_ids = sorted(runs["run"].unique())
    for r in run_ids:
        sub = runs[runs["run"] == r][["sid", "cat", "pol"]].rename(columns={"cat": f"cat_{r}", "pol": f"pol_{r}"})
        df = df.merge(sub, on="sid", how="left")
    lex = df["statement"].apply(lexicon_classify)
    df["cat_lex"] = [c for c, _ in lex]
    df["pol_lex"] = [p for _, p in lex]
    if run_ids:
        a = run_ids[0]
        df["llm_cat"], df["llm_pol"] = df[f"cat_{a}"], df[f"pol_{a}"]
        disagree_runs = (df[[f"cat_{r}" for r in run_ids]].nunique(axis=1) > 1) | \
                        (df[[f"pol_{r}" for r in run_ids]].nunique(axis=1) > 1)
        disagree_lex = (df["llm_cat"] != df["cat_lex"]) | (df["llm_pol"] != df["pol_lex"])
        df["review_reason"] = [
            "; ".join(x for x, f in (("LLM runs disagree", d1), ("lexicon disagrees", d2)) if f)
            for d1, d2 in zip(disagree_runs, disagree_lex, strict=True)]
    else:
        df["llm_cat"], df["llm_pol"] = df["cat_lex"], df["pol_lex"]
        df["review_reason"] = "no LLM run"
    df["red_flag"] = df["llm_pol"] == "neg"
    ev = evaluate(df, run_ids)
    comp = company_signals(df, "llm_cat", "llm_pol")
    return df, ev, comp


def run() -> dict:
    if not (AI_DIR / "a2_statements_gold.csv").exists():
        return pending("textflags", "5.2", "corpus missing")
    note = "stored LLM runs evaluated"
    if llm.available():
        new = AI_DIR / "a2_statements_new.csv"     # statements added by the weekly events stage
        if new.exists():
            rows = pd.read_csv(new)
            res = pd.concat([llm_classify(rows, "live-A"), llm_classify(rows, "live-B")])
            res.to_csv(config.PROCESSED_DIR / "text_flags_live.csv", index=False)
            note = f"LLM classified {len(rows)} new statements twice"
    df, ev, comp = build()
    df.to_csv(config.PROCESSED_DIR / "text_flags.csv", index=False)
    ev.to_csv(config.PROCESSED_DIR / "textflags_eval.csv", index=False)
    comp.to_csv(config.PROCESSED_DIR / "textflags_company.csv", index=False)
    llm_row = ev[ev["system"].str.startswith("LLM")].iloc[0] if (ev["system"].str.startswith("LLM")).any() else None
    return ok("textflags", statements=len(df), review_queue=int((df["review_reason"] != "").sum()),
              note=note + (f"; LLM category accuracy {llm_row['category_accuracy']:.0%}" if llm_row is not None else ""))


if __name__ == "__main__":  # pragma: no cover
    print(run())
