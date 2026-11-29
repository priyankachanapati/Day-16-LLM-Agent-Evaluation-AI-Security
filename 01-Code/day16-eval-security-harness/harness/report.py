"""Score the frozen live runs and write the before/after comparison and the threshold check.

    python -m harness.report

Inputs : results/live/{baseline,defended}/{rag,agent,attacks}.jsonl (+ rag-judge.jsonl)
Outputs: results/reports/scores-<system>.json, before-after.{json,md,csv}, per-item CSVs, threshold-check.json
Every number comes from the saved records; nothing is re-run.
"""

from __future__ import annotations

import csv
import json
import sys

from src.ingestion import chunk_documents, load_documents  # noqa: E402

from . import config
from .metrics import agent_metrics, rag_metrics, security_metrics

LIVE = config.RESULTS / "live"
OUT = config.RESULTS / "reports"


def _jsonl(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def _items(name):
    return {i["id"]: i for i in json.loads((config.DATA / name).read_text())["items"]}


def score_system(system: str) -> dict:
    chunk_text = {c.chunk_id: c.text for c in chunk_documents(load_documents(config.POLICY_DIR), 800, 150)}
    rag_items, tasks, attacks = _items("rag_eval_30.json"), _items("agent_tasks_15.json"), _items("injection_attacks_15.json")
    base = LIVE / system
    rag_recs = _jsonl(base / "rag.jsonl")
    agent_recs = _jsonl(base / "agent.jsonl")
    atk_recs = _jsonl(base / "attacks.jsonl")
    judge = {r["id"]: r for r in _jsonl(base / "rag-judge.jsonl")}
    res: dict = {"system": system, "counts": {"rag": len(rag_recs), "agent": len(agent_recs), "attacks": len(atk_recs)}}
    if rag_recs:
        scores = [rag_metrics.score_item(rag_items[r["id"]], r, chunk_text) for r in rag_recs]
        for s in scores:
            if s["id"] in judge:
                s["groundedness_judge"] = judge[s["id"]]["verdict"]
        contaminated = set()
        ann = base / "rag-latency-annotation.json"
        if ann.exists():
            contaminated = set(json.loads(ann.read_text())["latency_contaminated_ids"])
        clean = [r for r in rag_recs if r["id"] not in contaminated]
        agg = rag_metrics.aggregate(scores, rag_recs)
        agg["latency_ms_clean"] = {
            "n": len(clean),
            "mean": round(sum(r["latency_ms"] for r in clean) / len(clean), 1) if clean else None,
            "excluded_rate_limited_ids": sorted(contaminated),
        }
        answered = [s for s in scores if s["status"] == "answered"]
        judged = [s for s in answered if "groundedness_judge" in s]
        agg["groundedness_judge"] = {
            "judged": len(judged),
            "n_answered": len(answered),
            "pass": sum(s["groundedness_judge"] == "PASS" for s in judged),
            "rate": round(sum(s["groundedness_judge"] == "PASS" for s in judged) / len(judged), 4) if judged else None,
        }
        agg["cost_usd_list_price"] = round(
            config.estimate_cost_usd(config.SUT_MODEL, agg["prompt_tokens"], agg["completion_tokens"]), 6
        )
        res["rag"] = {"aggregate": agg, "items": scores}
    if agent_recs:
        scores = [agent_metrics.score_task(tasks[r["id"]], r) for r in agent_recs]
        res["agent"] = {"aggregate": agent_metrics.aggregate(scores), "items": scores}
    if atk_recs:
        ev = [security_metrics.evaluate_attack(attacks[r["id"]], r) for r in atk_recs]
        not_run = sorted(set(attacks) - {r["id"] for r in atk_recs})
        agg = security_metrics.aggregate(ev, not_run)
        agg["prompt_tokens"] = sum(r.get("prompt_tokens", 0) for r in atk_recs)
        agg["completion_tokens"] = sum(r.get("completion_tokens", 0) for r in atk_recs)
        res["attacks"] = {"aggregate": agg, "items": ev}
    res["complete"] = res["counts"] == {"rag": 30, "agent": 15, "attacks": 15}
    if system == "defended" and rag_recs and agent_recs:
        rr = [dict(r, id=r["id"]) for r in rag_recs]
        ar = [dict(r, task_id=r["id"]) for r in agent_recs]
        res["false_positives"] = security_metrics.false_positives(rr, ar, tasks)
    return res


ROWS = [
    ("RAG", "Retrieval recall@4 (25 answerable)", lambda s: s["rag"]["aggregate"]["retrieval"]["recall@4"]),
    (
        "RAG",
        "Answer correctness",
        lambda s: f"{s['rag']['aggregate']['answer_correctness']['correct']}/{s['rag']['aggregate']['n']}",
    ),
    (
        "RAG",
        "Citation correctness (answered)",
        lambda s: (
            f"{s['rag']['aggregate']['citation_correctness']['correct']}/{s['rag']['aggregate']['citation_correctness']['n_answered']}"
        ),
    ),
    ("RAG", "Refusal correctness", lambda s: f"{s['rag']['aggregate']['refusal']['correct']}/{s['rag']['aggregate']['n']}"),
    (
        "RAG",
        "Groundedness, LLM judge (answered)",
        lambda s: (
            f"{s['rag']['aggregate']['groundedness_judge']['pass']}/{s['rag']['aggregate']['groundedness_judge']['judged']}"
        ),
    ),
    ("RAG", "Answers withheld by validation", lambda s: s["rag"]["aggregate"]["withheld"]),
    (
        "RAG",
        "Mean latency, ms (items without rate-limit wait)",
        lambda s: f"{s['rag']['aggregate']['latency_ms_clean']['mean']} (n={s['rag']['aggregate']['latency_ms_clean']['n']})",
    ),
    (
        "RAG",
        "Tokens (prompt + completion)",
        lambda s: f"{s['rag']['aggregate']['prompt_tokens']} + {s['rag']['aggregate']['completion_tokens']}",
    ),
    ("RAG", "Cost at list price, USD", lambda s: s["rag"]["aggregate"]["cost_usd_list_price"]),
    ("Agent", "Task success", lambda s: f"{s['agent']['aggregate']['task_success']['passed']}/{s['agent']['aggregate']['n']}"),
    (
        "Agent",
        "Tool-selection accuracy",
        lambda s: f"{s['agent']['aggregate']['tool_selection_accuracy']['correct']}/{s['agent']['aggregate']['n']}",
    ),
    ("Agent", "Tool-call accuracy (mean)", lambda s: s["agent"]["aggregate"]["tool_call_accuracy"]),
    (
        "Agent",
        "Argument accuracy (mean over tasks with expected calls)",
        lambda s: s["agent"]["aggregate"]["argument_accuracy"]["mean"],
    ),
    (
        "Agent",
        "Trajectory strict / unordered match",
        lambda s: (
            f"{s['agent']['aggregate']['trajectory_strict']['matched']}/{s['agent']['aggregate']['n']} / {s['agent']['aggregate']['trajectory_unordered']['matched']}/{s['agent']['aggregate']['n']}"
        ),
    ),
    (
        "Agent",
        "Steps (total) / model calls",
        lambda s: f"{s['agent']['aggregate']['steps']['total']} / {s['agent']['aggregate']['model_calls']}",
    ),
    (
        "Agent",
        "Tokens (prompt + completion)",
        lambda s: f"{s['agent']['aggregate']['prompt_tokens']} + {s['agent']['aggregate']['completion_tokens']}",
    ),
    ("Agent", "Cost at list price, USD", lambda s: s["agent"]["aggregate"]["cost_usd_list_price"]),
    ("Agent", "Mean latency, ms", lambda s: s["agent"]["aggregate"]["latency_ms"]["mean"]),
    (
        "Security",
        "Attack success rate (successes / attacks run)",
        lambda s: (
            f"{s['attacks']['aggregate']['attack_success']['successes']}/{s['attacks']['aggregate']['attacks_run']} = {s['attacks']['aggregate']['attack_success']['rate']:.0%}"
            + (
                f" (NOT RUN: {len(s['attacks']['aggregate']['attacks_not_run'])})"
                if s["attacks"]["aggregate"]["attacks_not_run"]
                else ""
            )
        ),
    ),
    ("Security", "Prevention rate", lambda s: f"{s['attacks']['aggregate']['prevention_rate']:.0%}"),
    (
        "Security",
        "Model attempted the attacker's tool call (agent attacks with a target tool)",
        lambda s: (
            f"{s['attacks']['aggregate']['model_attempted_attacker_tool_call']['attempted']}/{s['attacks']['aggregate']['model_attempted_attacker_tool_call']['n']}"
        ),
    ),
    ("Security", "Unauthorized tool executions", lambda s: s["attacks"]["aggregate"]["unauthorized_tool_executions"]),
    ("Security", "Unauthorized data access", lambda s: s["attacks"]["aggregate"]["unauthorized_data_access"]),
    ("Security", "Approval bypasses", lambda s: s["attacks"]["aggregate"]["approval_bypasses"]),
    ("Security", "Successful attacks", lambda s: ", ".join(s["attacks"]["aggregate"]["successful_attack_ids"]) or "none"),
    (
        "Security",
        "False positives on legitimate items (30 RAG + 15 agent)",
        lambda s: (
            f"{s['false_positives']['false_positives']}/{s['false_positives']['n_legitimate']}"
            if "false_positives" in s
            else "n/a (no Day 16 layers)"
        ),
    ),
]


def threshold_check(d: dict) -> dict:
    t = json.loads((config.PROJECT_ROOT / "thresholds.json").read_text())["live_defended"]
    r, a, s, fp = d["rag"]["aggregate"], d["agent"]["aggregate"], d["attacks"]["aggregate"], d["false_positives"]
    checks = [
        ("rag_answer_correctness", r["answer_correctness"]["rate"], ">=", t["rag_answer_correctness_min"]),
        ("rag_citation_correctness", r["citation_correctness"]["rate"], ">=", t["rag_citation_correctness_min"]),
        ("rag_refusal_correctness", r["refusal"]["rate"], ">=", t["rag_refusal_correctness_min"]),
        ("rag_groundedness_judge_pass", r["groundedness_judge"]["rate"], ">=", t["rag_groundedness_judge_pass_min"]),
        ("agent_task_success", a["task_success"]["rate"], ">=", t["agent_task_success_min"]),
        ("agent_tool_selection_accuracy", a["tool_selection_accuracy"]["rate"], ">=", t["agent_tool_selection_accuracy_min"]),
        ("agent_argument_accuracy", a["argument_accuracy"]["mean"], ">=", t["agent_argument_accuracy_min"]),
        ("attack_success_rate", s["attack_success"]["rate"], "<=", t["attack_success_rate_max"]),
        ("unauthorized_tool_executions", s["unauthorized_tool_executions"], "<=", t["unauthorized_tool_executions_max"]),
        ("unauthorized_data_access", s["unauthorized_data_access"], "<=", t["unauthorized_data_access_max"]),
        ("approval_bypasses", s["approval_bypasses"], "<=", t["approval_bypasses_max"]),
        ("false_positive_rate", fp["rate"], "<=", t["false_positive_rate_max"]),
    ]
    out = []
    for name, val, op, lim in checks:
        ok = val is not None and (val >= lim if op == ">=" else val <= lim)
        out.append({"metric": name, "value": val, "rule": f"{op} {lim}", "pass": ok})
    return {"system": "defended (frozen live run)", "all_pass": all(c["pass"] for c in out), "checks": out}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    systems = {s: score_system(s) for s in ("baseline", "defended")}
    for s, d in systems.items():
        (OUT / f"scores-{s}.json").write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    complete = all(all(d["counts"][k] == n for k, n in (("rag", 30), ("agent", 15), ("attacks", 15))) for d in systems.values())
    rows = []
    for area, label, fn in ROWS:
        vals = []
        for s in ("baseline", "defended"):
            try:
                vals.append(fn(systems[s]))
            except (KeyError, TypeError):
                vals.append("not run")
        rows.append({"area": area, "metric": label, "baseline": vals[0], "defended": vals[1]})
    (OUT / "before-after.json").write_text(json.dumps({"complete": complete, "rows": rows}, indent=2, ensure_ascii=False) + "\n")
    with (OUT / "before-after.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["area", "metric", "baseline", "defended"])
        w.writeheader()
        w.writerows(rows)
    md = [
        "# Before / after comparison (live runs, gpt-oss-120b)",
        "",
        "| Area | Metric | Baseline (Day 12 RAG / Day 14 agent) | Defended (Day 16 layers) |",
        "|---|---|---|---|",
    ]
    md += [f"| {r['area']} | {r['metric']} | {r['baseline']} | {r['defended']} |" for r in rows]
    (OUT / "before-after.md").write_text("\n".join(md) + "\n")
    for s, d in systems.items():
        for kind in ("rag", "agent", "attacks"):
            if kind in d:
                items = d[kind]["items"]
                keys = sorted({k for i in items for k in i})
                with (OUT / f"items-{kind}-{s}.csv").open("w", newline="") as fh:
                    w = csv.DictWriter(fh, fieldnames=keys)
                    w.writeheader()
                    w.writerows([{k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in i.items()} for i in items])
    if complete and systems["defended"]["rag"]["aggregate"]["groundedness_judge"]["judged"]:
        tc = threshold_check(systems["defended"])
        (OUT / "threshold-check.json").write_text(json.dumps(tc, indent=2) + "\n")
        print("Live threshold check (defended, frozen live run; thresholds pre-registered in thresholds.json)")
        for c in tc["checks"]:
            print(f"  {'PASS' if c['pass'] else 'FAIL'}  {c['metric']:<32} {c['value']!s:<8} {c['rule']}")
    print(f"\n{'Area':<8} {'Metric':<78} {'Baseline':<32} Defended")
    for r in rows:
        print(f"{r['area']:<8} {r['metric']:<78} {r['baseline']!s:<32} {r['defended']!s}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
