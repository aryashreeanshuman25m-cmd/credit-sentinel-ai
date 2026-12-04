"""A5 insight and credit-memo agent (Tracker step 5.7; production prompt P16).

For each company:
  1. build_facts()   one JSON object with every number the narrative may use (CDPS, pillars, top
                     drivers, all 28 indicators, financials, post-period filings, text flags,
                     anomaly drivers, disclosure facts, covenant library, decision)
  2. narrative       LLM with prompts/P16_credit_memo.md at temperature 0.1, run twice;
                     without an API key a deterministic template narrative is produced instead
  3. guard (A6)      numeric check (+/-0.5%), direction check, dual-run agreement; a narrative that
                     fails the numeric check is not published - the template text is shown instead
Outputs  data/processed/facts/<ID>.json, data/processed/narratives.json,
         data/processed/a5_guard.csv (guard results; combined into the reliability log by pipeline/reliability.py)
Stored runs for the sample memo: data/raw/ai/a5_runs/<ID>_<run>.json
"""
from __future__ import annotations

import json
import re

import pandas as pd

from . import config, guard, llm
from ._stage import ok, pending

FACTS_DIR = config.PROCESSED_DIR / "facts"
RUNS_DIR = config.RAW_DIR / "ai" / "a5_runs"


def _r(x, n=2):
    try:
        return None if pd.isna(x) else round(float(x), n)
    except (TypeError, ValueError):
        return x


def build_facts(cid: str) -> dict:
    P = config.PROCESSED_DIR
    c = pd.read_csv(P / "cdps_latest.csv").set_index("id").loc[cid]
    ind = pd.read_csv(P / "cdps_indicators.csv")
    ind = ind[ind["id"] == cid]
    a = pd.read_csv(P / "analysis_annual.csv")
    a = a[a["id"] == cid].set_index("fy")
    pa = pd.read_csv(P / "panel_annual.csv")
    pa = pa[pa["id"] == cid].set_index("fy")
    br = pd.read_csv(P / "profit_bridge.csv")
    br = br[br["id"] == cid].set_index("fy")
    names = {x["id"]: x["name"] for x in config.universe()["companies"]}

    drivers = []
    for code in str(c["top_drivers"]).split(";"):
        r = ind[ind["code"] == code].iloc[0]
        drivers.append({"code": code, "name": r["name"], "value": _r(r["value"], 3), "score": _r(r["score"], 1),
                        "points_added": _r(r["contribution"], 2)})
    indicators = {r["code"]: {"name": r["name"], "value": _r(r["value"], 3), "score": _r(r["score"], 1)}
                  for _, r in ind.iterrows()}
    fin = {}
    for fy in ("FY25", "FY26"):
        if fy in a.index:
            fin.update({f"revenue_{fy.lower()}": _r(pa.loc[fy, "revenue"], 0), f"pat_{fy.lower()}": _r(a.loc[fy, "pat"], 0),
                        f"cfo_{fy.lower()}": _r(a.loc[fy, "cfo"], 0), f"ebitda_{fy.lower()}": _r(a.loc[fy, "ebitda"], 0),
                        f"dso_incl_contract_assets_days_{fy.lower()}": _r(a.loc[fy, "dso_incl_ca"], 1),
                        f"net_debt_{fy.lower()}": _r(pa.loc[fy, "net_debt"], 1),
                        f"borrowings_{fy.lower()}": _r(pa.loc[fy, "borrowings"], 0)})
    if {"FY25", "FY26"} <= set(a.index):
        fin.update({"revenue_change_fy26": _r(pa.loc["FY26", "revenue"] / pa.loc["FY25", "revenue"] - 1, 3),
                    "nd_ebitda_fy26": _r(a.loc["FY26", "nd_ebitda"], 2), "icr_ebit_fy26": _r(a.loc["FY26", "icr_ebit"], 2),
                    "cash_dscr_fy26": _r(a.loc["FY26", "cash_dscr"], 2)})
    if "FY26" in br.index:
        pbt = br.loc["FY26", "pbt"]
        fin.update({"core_share_of_pbt_fy26": _r(br.loc["FY26", "core_operating_pbt"] / pbt, 3),
                    "exceptional_share_of_pbt_fy26": _r(br.loc["FY26", "exceptional_items"] / pbt, 3),
                    "other_income_share_of_pbt_fy26": _r(br.loc["FY26", "other_income_ordinary"] / pbt, 3)})
        fin.update({"pbt_fy26": _r(br.loc["FY26", "pbt"], 0),
                    "core_operating_pbt_fy26": _r(br.loc["FY26", "core_operating_pbt"], 0),
                    "exceptional_items_fy26": _r(br.loc["FY26", "exceptional_items"], 1),
                    "other_income_ordinary_fy26": _r(br.loc["FY26", "other_income_ordinary"], 1),
                    "finance_cost_fy26": _r(br.loc["FY26", "interest"], 0)})
    hy = pd.read_csv(P / "panel_halfyear.csv")
    hy = hy[(hy["id"] == cid)].set_index("period_end")
    post = {}
    if "2026-09-30" in hy.index and "2026-03-31" in hy.index:
        post = {"period": "H1 FY27 (six months to 30-Sep-2026, filed)",
                "cfo_h1_fy27": _r(hy.loc["2026-09-30", "cfo"], 1),
                "trade_receivables_mar26": _r(hy.loc["2026-03-31", "trade_receivables"], 1),
                "trade_receivables_sep26": _r(hy.loc["2026-09-30", "trade_receivables"], 1),
                "borrowings_mar26": _r(hy.loc["2026-03-31", "borrowings"], 1),
                "borrowings_sep26": _r(hy.loc["2026-09-30", "borrowings"], 1),
                "pat_h1_fy27": _r(hy.loc["2026-09-30", "pat"], 1)}
        for k, a_, b_ in (("receivables_change_h1", "trade_receivables_sep26", "trade_receivables_mar26"),
                          ("borrowings_change_h1", "borrowings_sep26", "borrowings_mar26")):
            if post.get(a_) is not None and post.get(b_) is not None:
                post[k] = _r(post[a_] - post[b_], 1)
    an = pd.read_csv(P / "anomaly_latest.csv").set_index("id")
    tf = pd.read_csv(P / "text_flags.csv")
    tf = tf[(tf["id"] == cid) & (tf["llm_pol"] == "neg")]
    dfl = pd.read_csv(P / "disclosure_flags.csv").set_index("id")
    cov_lib = [{"id": x["id"], "name": x["name"], "threshold": x["threshold"], "drivers": x["drivers"]}
               for x in config.covenants()["covenants"]]
    ko = pd.read_csv(P / "knockouts.csv")
    ko = ko[ko["id"] == cid]
    rt = pd.read_csv(config.RAW_DIR / "ratings_history.csv").query("id == @cid").sort_values("date").tail(1)
    prev = _r(c["previous_cdps"])
    return {
        "company": names.get(cid, cid), "id": cid, "as_of": c["as_of"], "basis": "consolidated, Rs crore",
        "model_version": c["model_version"],
        "cdps": _r(c["cdps"]), "band": c["band"], "previous_cdps": prev,
        "cdps_change": _r(c["cdps"] - prev) if prev is not None else None,
        "trajectory": c["trajectory"], "trajectory_basis": c["trajectory_basis"],
        "decision": {"applied_band": c["applied_band"], "action": c["action"], "limit_stance": c["limit_stance"],
                     "pricing": c["pricing"], "monitoring": c["monitoring"]},
        "pillars": {p: _r(c[f"pillar_{p}"], 1) for p in ("EQ", "CF", "LS", "FR", "MK")},
        "knock_outs": [{"ko": r["ko"], "reason": r["reason"]} for _, r in ko.iterrows()],
        "top_drivers": drivers,
        "selected_covenants": str(c["covenants"]).split(";") if pd.notna(c["covenants"]) else [],
        "indicators": indicators,
        "financials": fin,
        "post_period": post,
        "anomaly": {"percentile": _r(an.loc[cid, "FR8_value"], 2), "quarter": an.loc[cid, "period"],
                    "top_contributors": an.loc[cid, "top_contributors"]} if cid in an.index else {},
        "text_red_flags": [{"sid": r["sid"], "date": r["date"], "category": r["llm_cat"], "statement": r["statement"]}
                           for _, r in tf.iterrows()],
        "disclosure": {"auditor": dfl.loc[cid, "auditor"], "opinion": dfl.loc[cid, "opinion"],
                       "emphasis_of_matter": dfl.loc[cid, "emphasis_of_matter"],
                       "audit_signal_FR7": _r(dfl.loc[cid, "FR7_audit_signal"], 0),
                       "audit_trail_exception": dfl.loc[cid, "audit_trail_exception"]} if cid in dfl.index else {},
        "latest_rating": f"{rt['agency'].iloc[0]} {rt['rating'].iloc[0]} / {rt['outlook_watch'].iloc[0]} "
                         f"({rt['action'].iloc[0]}, {rt['date'].iloc[0]})" if len(rt) else "",
        "covenant_library": cov_lib,
        "pricing_note": config.weights()["pricing_disclaimer"],
    }


def guard_rules(f: dict) -> dict:
    fin, post = f["financials"], f.get("post_period", {})
    d = lambda a, b: (a - b) if a is not None and b is not None else None  # noqa: E731
    return {
        "CDPS": (("cdps", "score rose", "score fell"), f.get("cdps_change")),
        "revenue": (("revenue",), d(fin.get("revenue_fy26"), fin.get("revenue_fy25"))),
        "receivables": (("receivable",), d(post.get("trade_receivables_sep26"), post.get("trade_receivables_mar26"))),
        "borrowings": (("borrowing",), d(post.get("borrowings_sep26"), post.get("borrowings_mar26"))),
        "DSO": (("debtor days", "dso", "receivable days"),
                d(fin.get("dso_incl_contract_assets_days_fy26"), fin.get("dso_incl_contract_assets_days_fy25"))),
        "PAT": (("pat ", "net profit"), d(fin.get("pat_fy26"), fin.get("pat_fy25"))),
    }


def memo_text(m: dict) -> str:
    parts = [i.get("text", "") for i in m.get("insights", [])]
    parts += [f"{x.get('item', '')} {x.get('evidence_to_request', '')}" for x in m.get("investigate", [])]
    parts += [x.get("rationale", "") for x in m.get("covenants", [])]
    parts.append(m.get("memo", ""))
    return " ".join(parts)


def check(m: dict, facts: dict, output_id: str, prompt: str, route: str) -> tuple[bool, list[dict]]:
    text = memo_text(m)
    clean = re.sub(r"\[[^\]]*\]", "", text)           # drop [field] citations before the checks
    num = guard.check_numbers(clean, facts)
    dirs = guard.check_directions(clean, guard_rules(facts))
    cov_ok = set(x.get("id") for x in m.get("covenants", [])) <= {c["id"] for c in facts["covenant_library"]}
    rows = [
        {"module": "A5", "output_id": output_id, "prompt": prompt, "model_route": route, "check": "numeric",
         "result": "pass" if num.passed else "fail", "metric": f"{num.numbers_checked - len(num.unverified)}/{num.numbers_checked}",
         "detail": "; ".join(num.unverified)},
        {"module": "A5", "output_id": output_id, "prompt": prompt, "model_route": route, "check": "direction",
         "result": "pass" if not dirs else "fail", "metric": len(dirs), "detail": " | ".join(dirs)},
        {"module": "A5", "output_id": output_id, "prompt": prompt, "model_route": route, "check": "covenant IDs in library",
         "result": "pass" if cov_ok else "fail", "metric": "", "detail": ""},
    ]
    return num.passed and not dirs and cov_ok, rows


def structured(m: dict) -> dict:
    return {"covenant_ids": sorted({x.get("id") for x in m.get("covenants", [])}),
            "insight_pillars": sorted({x.get("pillar") for x in m.get("insights", [])}),
            "high_severity_pillars": sorted({x.get("pillar") for x in m.get("insights", []) if x.get("severity") == "high"})}


# What to ask for when an indicator is a top driver (used by the template narrative and the cockpit).
INVESTIGATE = {
    "EQ1": ("Profit not turning into cash", "Three-year bridge from PAT to CFO with the largest working-capital movements."),
    "EQ2": ("High accruals", "Schedule of unbilled revenue, contract assets and provisions with movement over the year."),
    "EQ3": ("Beneish M-score in the watch zone", "Receivable, gross-margin and asset-quality drivers of the M-score; revenue-recognition policy notes."),
    "EQ4": ("Profit relies on non-operating income", "Schedule of other income and exceptional gains with the related cash receipts; project-wise EBITDA."),
    "CF1": ("Weak cash conversion", "Rolling 12-month CFO / EBITDA by quarter and the collections plan for the largest projects."),
    "CF2": ("Negative free cash flow", "Capex plan, equity commitments to SPVs and funding sources for the next four quarters."),
    "CF3": ("Long cash conversion cycle", "Ageing of receivables and contract assets beyond 180 days, by client (NHAI, state, private)."),
    "CF4": ("Working capital days rising", "Drawn versus sanctioned working-capital limits and the reason for the increase in NWC days."),
    "CF5": ("Volatile operating cash flow", "Quarterly CFO with explanations for large swings; advances received and repaid."),
    "LS1": ("High leverage", "Debt maturity profile for the next four quarters and the deleveraging plan, including use of monetisation proceeds."),
    "LS2": ("Thin interest cover", "Interest cost by facility, rate reset dates and EBIT forecast for the next two quarters."),
    "LS3": ("Debt service cover below comfort", "Cash-flow forecast against scheduled repayments; liquidity buffer and undrawn lines."),
    "LS4": ("Low Altman Z''", "Working-capital and retained-earnings drivers; any covenant tests already near trigger."),
    "LS5": ("High Ohlson distress probability", "Liquidity, leverage and recent loss drivers behind the O-score; refinancing plans."),
    "LS6": ("Low Piotroski F-score", "Which of the nine fundamentals deteriorated and management's explanation."),
    "FR1": ("Receivables growing faster than revenue", "Client-wise receivable and contract-asset movement, disputed claims and arbitration awards."),
    "FR2": ("Montier C-score warning", "Explanation for the earnings-versus-cash gap, DSO and DSI increases and asset growth."),
    "FR3": ("Dechow F-score above normal", "Accrual and receivable drivers of the F-score; any change in accounting estimates."),
    "FR4": ("Unusual digit pattern in reported numbers", "Treat as a weak signal: reconcile the line items with the largest deviations to source schedules."),
    "FR5": ("Exposure to related parties", "List of loans, investments and guarantees to SPVs and related parties with security and repayment terms."),
    "FR6": ("Large contingent liabilities", "Status, probability and timing of the largest contingent claims and guarantees."),
    "FR7": ("Audit and disclosure signal", "Auditor's emphasis-of-matter and key audit matters; management response and resolution status."),
    "FR8": ("Anomalous recent quarter", "Explanation for the quarter's unusual ratios flagged by the anomaly model."),
    "MK1": ("Stock has underperformed the index", "Market and analyst view on order book, execution and balance-sheet concerns."),
    "MK2": ("Deep share-price drawdown", "Events behind the drawdown; any margin calls on pledged shares."),
    "MK3": ("Promoter pledge", "Pledge agreements, lenders, margin triggers and promoter plans to release the pledge."),
    "MK4": ("Adverse rating action", "Rating rationale, agency sensitivities and the company's plan to address them."),
    "MK5": ("Governance or regulatory event", "Status of the investigation, debarment or regulatory order and its effect on bidding and payments."),
}


def investigate_items(codes: list[str]) -> list[dict]:
    return [{"item": INVESTIGATE[c][0], "evidence_to_request": INVESTIGATE[c][1], "fields": [c]}
            for c in codes if c in INVESTIGATE]


def template(f: dict) -> dict:
    """Deterministic narrative used when no LLM is available or the LLM output fails the guard."""
    drv = ", ".join(f"{d['name']} ({d['value']})" for d in f["top_drivers"])
    kos = "; ".join(k["ko"] for k in f["knock_outs"]) or "none"
    memo = (f"{f['company']}: CDPS {f['cdps']} ({f['band']}), trajectory {f['trajectory']} against "
            f"{f['previous_cdps']}. Main drivers: {drv}. Knock-outs: {kos}. Recommended action: "
            f"{f['decision']['action']} ({f['decision']['applied_band']} band after trajectory); "
            f"monitoring: {f['decision']['monitoring']}.")
    return {"insights": [{"text": f"{d['name']} at {d['value']} adds {d['points_added']} points to the CDPS.",
                          "pillar": d["code"][:2], "severity": "high" if d["score"] and d["score"] >= 75 else "medium",
                          "fields": [d["code"]]} for d in f["top_drivers"]],
            "investigate": investigate_items([d["code"] for d in f["top_drivers"]]), "covenants": [{"id": c, "rationale": "linked to a top CDPS driver"}
                                             for c in f["selected_covenants"]],
            "memo": memo, "source": "template"}


def llm_memo(f: dict, run_id: str) -> dict:
    text = (config.PROMPTS_DIR / "P16_credit_memo.md").read_text(encoding="utf-8")
    system, user = text.split("## User", 1)
    user = (user.replace("{company_name}", f["company"]).replace("{company_id}", f["id"])
            .replace("{period}", f["as_of"]).replace("{cdps}", str(f["cdps"])).replace("{band}", f["band"])
            .replace("{trajectory}", f["trajectory"]).replace("{action}", f["decision"]["action"])
            .replace("{facts_json}", json.dumps(f, ensure_ascii=False)))
    reply = llm.complete(system.replace("## System", "").strip(), user.strip(), max_tokens=2500, temperature=0.1)
    m = re.search(r"\{.*\}", reply, re.S)
    out = json.loads(m.group(0)) if m else {}
    out["source"] = f"llm {run_id}"
    return out


def run() -> dict:
    if not (config.PROCESSED_DIR / "cdps_latest.csv").exists():
        return pending("narrative", "5.7", "waiting for cdps_latest.csv")
    FACTS_DIR.mkdir(parents=True, exist_ok=True)
    ids = pd.read_csv(config.PROCESSED_DIR / "cdps_latest.csv")["id"].tolist()
    narratives, log_rows, published = {}, [], 0
    for cid in ids:
        f = build_facts(cid)
        (FACTS_DIR / f"{cid}.json").write_text(json.dumps(f, indent=2, ensure_ascii=False), encoding="utf-8")
        runs = {}
        if llm.available():
            for rid in ("A", "B"):
                try:
                    runs[rid] = llm_memo(f, rid)
                except Exception as exc:  # noqa: BLE001
                    log_rows.append({"module": "A5", "output_id": f"{cid}-{rid}", "check": "llm call",
                                     "result": "error", "detail": llm.redact(exc)[:200]})
            route = f"{llm.provider()} via pipeline/llm.py"
        if not runs:   # no key, or every live call failed (quota, 403): fall back to stored runs
            for p in sorted(RUNS_DIR.glob(f"{cid}_*.json")) if RUNS_DIR.exists() else []:
                runs[p.stem.split("_", 1)[1]] = json.loads(p.read_text(encoding="utf-8"))
            route = "stored run" if not llm.available() else "stored run (live LLM call failed)"
        chosen, status = template(f), "template (no verified LLM narrative)"
        passed = {}
        for rid, m in runs.items():
            okk, rows = check(m, f, f"{cid}-{rid}", "P16 v1.0", m.get("model_route", route))
            log_rows += rows
            passed[rid] = okk
        if len(runs) >= 2:
            ka, kb = list(runs)[:2]
            score, detail = guard.dual_run_agreement(structured(runs[ka]), structured(runs[kb]))
            log_rows.append({"module": "A5", "output_id": f"{cid}-{ka}v{kb}", "prompt": "P16 v1.0",
                             "model_route": "dual run", "check": "dual-run agreement",
                             "result": "pass" if score >= 0.9 else "review", "metric": round(score, 3),
                             "detail": json.dumps(detail)})
        good = [rid for rid, okk in passed.items() if okk]
        if good:
            chosen, status = runs[good[0]], f"LLM run {good[0]} (guard passed)"
            published += 1
        narratives[cid] = {"status": status, "as_of": f["as_of"], **chosen}
    (config.PROCESSED_DIR / "narratives.json").write_text(json.dumps(narratives, indent=2, ensure_ascii=False),
                                                          encoding="utf-8")
    pd.DataFrame(log_rows, columns=[c for c in guard.LOG_FIELDS if c not in ("ts", "analyst_signoff")]).to_csv(
        config.PROCESSED_DIR / "a5_guard.csv", index=False)
    return ok("narrative", companies=len(ids), llm_published=published,
              note="LLM available" if llm.available() else "no API key: stored or template narratives")


if __name__ == "__main__":  # pragma: no cover
    print(run())
