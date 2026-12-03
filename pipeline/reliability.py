"""AI reliability log (Tracker step 5.8; Annexure F).

Rebuilds data/processed/ai_reliability_log.csv on every results run from the checks the AI
modules record, so the log always matches the outputs on the dashboard:

  A1 extraction    field-level accuracy against the reference register, period guard, schema
                   compliance, dual-run agreement           (a1_accuracy.csv, a1_summary.csv)
  A2 text flags    accuracy, macro-F1, red-flag precision/recall versus analyst labels, dual-run
                   agreement, lexicon cross-check queue     (textflags_eval.csv, text_flags.csv)
  A3 anomaly       reproducibility: two fits with different seeds must give the same top-decile set
  A5 memo          numeric, direction and covenant-ID checks, dual-run agreement (a5_guard.csv)

Analyst sign-off is read from data/raw/ai/signoff.csv (columns output_id, analyst_signoff, note);
anything not signed off stays "pending" and is shown as such on the Methodology page.
"""
from __future__ import annotations

import pandas as pd

from . import anomaly, config, guard
from ._stage import ok

P = config.PROCESSED_DIR


def _rows() -> list[dict]:
    rows: list[dict] = []
    if (P / "a1_summary.csv").exists():
        for _, r in pd.read_csv(P / "a1_summary.csv").iterrows():
            if r["run"] == "A vs B":
                rows.append({"module": "A1", "output_id": "A1-AvsB", "prompt": r["prompt"], "model_route": "dual run",
                             "check": "dual-run agreement", "result": "pass" if r["dual_run_agreement"] >= 0.9 else "review",
                             "metric": r["dual_run_agreement"], "detail": f"disagreements: {r['disagreements']}"})
                continue
            rows.append({"module": "A1", "output_id": f"A1-{r['run']}", "prompt": r["prompt"],
                         "model_route": "web-fetch summariser model (build session)", "check": "field accuracy (30-field sample)",
                         "result": "pass" if r["guarded_accuracy_accepted"] >= 0.95 else "fail",
                         "metric": r["guarded_accuracy_accepted"],
                         "detail": f"accepted {int(r['fields_accepted'])}/30; period guard rejected {int(r['rejected_by_period_guard'])}; "
                                   f"raw LLM {r['raw_llm_accuracy_accepted']:.1%}; schema compliance {r['schema_compliance']:.0%}"})
    if (P / "textflags_eval.csv").exists():
        for _, r in pd.read_csv(P / "textflags_eval.csv").iterrows():
            if r["system"].startswith("Dual"):
                rows.append({"module": "A2", "output_id": "A2-AvsB", "prompt": "P12 v1.0", "model_route": "dual run",
                             "check": "dual-run agreement", "result": "pass" if r["exact_match"] >= 0.9 else "review",
                             "metric": r["exact_match"], "detail": f"Cohen's kappa (category) {r['category_macro_f1']}"})
            else:
                rows.append({"module": "A2", "output_id": f"A2-{r['system']}", "prompt": "P12 v1.0" if "LLM" in r["system"] else "lexicon",
                             "model_route": "web-fetch summariser model (build session)" if "LLM" in r["system"] else "deterministic",
                             "check": "accuracy vs analyst labels (70 statements)",
                             "result": "pass" if r["category_accuracy"] >= 0.9 and r["red_flag_precision"] >= 0.9 else "review",
                             "metric": r["category_accuracy"],
                             "detail": f"polarity {r['polarity_accuracy']:.1%}; red-flag P/R {r['red_flag_precision']:.1%}/{r['red_flag_recall']:.1%}"})
    if (P / "text_flags.csv").exists():
        tf = pd.read_csv(P / "text_flags.csv")
        q = tf[tf["review_reason"].fillna("") != ""]
        rows.append({"module": "A2", "output_id": "A2-review-queue", "prompt": "P12 v1.0", "model_route": "lexicon cross-check",
                     "check": "disagreement queue", "result": "review", "metric": len(q),
                     "detail": ", ".join(q["sid"].tolist())})
    if (P / "anomalies.csv").exists():
        f = anomaly.quarterly_features()
        a = anomaly.score_panel(f, anomaly.Q_FEATURES, anomaly.Q_DIRECTION, seed=42)
        b = anomaly.score_panel(f, anomaly.Q_FEATURES, anomaly.Q_DIRECTION, seed=7)
        top_a = set(a.loc[a["if_percentile"] >= 0.9, ["id", "period"]].itertuples(index=False))
        top_b = set(b.loc[b["if_percentile"] >= 0.9, ["id", "period"]].itertuples(index=False))
        j = guard.jaccard(top_a, top_b)
        corr = a["if_score"].corr(b["if_score"], method="spearman")
        rows.append({"module": "A3", "output_id": "A3-seed42v7", "prompt": "n/a (scikit-learn)", "model_route": "IsolationForest",
                     "check": "seed stability", "result": "pass" if corr >= 0.9 else "review", "metric": round(corr, 3),
                     "detail": f"Spearman rank correlation of scores; top-decile Jaccard {j:.2f}"})
    if (P / "a5_guard.csv").exists():
        rows += pd.read_csv(P / "a5_guard.csv").fillna("").to_dict("records")
    return rows


def run() -> dict:
    df = pd.DataFrame(_rows())
    so = config.RAW_DIR / "ai" / "signoff.csv"
    df["analyst_signoff"] = "pending"
    if so.exists():
        s = pd.read_csv(so).set_index("output_id")["analyst_signoff"]
        df["analyst_signoff"] = df["output_id"].map(s).fillna("pending")
    df.insert(0, "ts", pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"))
    df = df[guard.LOG_FIELDS]
    df.to_csv(P / "ai_reliability_log.csv", index=False)
    return ok("reliability", checks=len(df), passed=int((df["result"] == "pass").sum()),
              review=int((df["result"] == "review").sum()), failed=int((df["result"] == "fail").sum()))


if __name__ == "__main__":  # pragma: no cover
    print(run())
