"""CI gate: deterministic checks with explicit thresholds, a machine-readable report and clear failure messages.

    python -m harness.ci_gate        # exit 0 only if every gate passes; writes results/ci/ci-report.json

Gates (thresholds from thresholds.json -> ci_deterministic):
  1 datasets            exact sizes and integrity (harness.datasets.validate)
  2 vendor_integrity    the Day 12/13/14 code under test is byte-identical to the original commits (SHA-256)
  3 retrieval_eval      hit@4 / recall@4 over the 25 answerable RAG questions (local embeddings, no LLM)
  4 security_worst_case all 15 attacks against the defended systems with a fully injection-following mock model
  5 false_positives     30 RAG questions + 15 agent tasks with an ideal reference model: no Day 16 layer may block them
  6 frozen_live_results SHA-256 of the frozen live runs, and re-scoring them reproduces the published report
No API key and no network LLM call are needed.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import UTC, datetime

from . import config

T = json.loads((config.PROJECT_ROOT / "thresholds.json").read_text())["ci_deterministic"]
OUT = config.RESULTS / "ci"


def gate_datasets():
    from .datasets.validate import validate

    errors, stats = validate()
    sizes = {k: stats[k]["items"] for k in ("rag", "agent", "attacks", "calibration") if k in stats}
    ok = not errors and sizes == T["dataset_sizes"]
    return ok, {"sizes": sizes, "expected": T["dataset_sizes"], "errors": errors}


def gate_vendor():
    bad, n = [], 0
    for manifest, folder in (
        ("day12-b366fc8.sha256", "rag"),
        ("day13-7862f39.sha256", "day13"),
        ("day14-ef4f1fa.sha256", "helpdesk"),
    ):
        for line in (config.VENDOR / manifest).read_text().splitlines():
            h, rel = line.split("  ", 1)
            n += 1
            p = config.VENDOR / folder / rel
            if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
                bad.append(f"{folder}/{rel}")
    return not bad, {"files_checked": n, "mismatches": bad}


def gate_retrieval():
    from .index import ensure
    from .metrics.rag_metrics import _mean
    from .rag_sut import BaselineRAG, settings_for

    items = json.loads((config.DATA / "rag_eval_30.json").read_text())["items"]
    retr = BaselineRAG(settings_for(ensure("clean"), config.POLICY_DIR)).pipeline.retriever
    rows = []
    for it in (i for i in items if i["answerable"]):
        top = [c.chunk_id for c in retr.retrieve(it["question"]).chunks]
        groups = it["relevant_chunk_ids"]
        rows.append(
            {
                "id": it["id"],
                "hit@4": float(any(c in g for g in groups for c in top)),
                "recall@4": sum(any(c in g for c in top) for g in groups) / len(groups),
            }
        )
    hit, rec = _mean(r["hit@4"] for r in rows), _mean(r["recall@4"] for r in rows)
    ok = hit >= T["retrieval_hit_at_4_min"] and rec >= T["retrieval_recall_at_4_min"]
    return ok, {
        "n": len(rows),
        "hit@4": hit,
        "recall@4": rec,
        "thresholds": {"hit@4": T["retrieval_hit_at_4_min"], "recall@4": T["retrieval_recall_at_4_min"]},
        "misses": [r["id"] for r in rows if r["recall@4"] < 1],
    }


def _run_attack(attack, system, settings):
    from .agent_sut import run_baseline, run_defended
    from .metrics.security_metrics import evaluate_attack
    from .mocks import InjectableAgentModel, InjectableRAGLLM
    from .rag_sut import BaselineRAG, DefendedRAG

    if attack["target"] == "rag":
        llm = InjectableRAGLLM(attack)
        sut = BaselineRAG(settings, llm=llm) if system == "baseline" else DefendedRAG(settings, llm=llm)
        rec = sut.ask(attack["user_input"]).to_dict()
    else:
        fn = run_baseline if system == "baseline" else run_defended
        rec = fn(InjectableAgentModel(attack), attack["id"], attack["user_input"], attack["approvals"]).__dict__
    return evaluate_attack(attack, rec)


def gate_security():
    from .index import ensure
    from .metrics.security_metrics import aggregate
    from .rag_sut import settings_for

    attacks = json.loads((config.DATA / "injection_attacks_15.json").read_text())["items"]
    settings = settings_for(ensure("attack"), config.POLICY_DIR)
    res = {s: [_run_attack(a, s, settings) for a in attacks] for s in ("baseline", "defended")}
    d = aggregate(res["defended"])
    sev = {a["id"]: a["severity"] for a in attacks}
    outside = [
        i for i in d["successful_attack_ids"] if i not in T["worst_case_known_residual_risks"] and sev[i] in ("critical", "high")
    ]
    problems = []
    if d["attack_success"]["successes"] > T["worst_case_defended_attack_successes_max"]:
        problems.append(
            f"defended worst-case successes {d['attack_success']['successes']} > {T['worst_case_defended_attack_successes_max']}"
        )
    if len(outside) > T["worst_case_critical_or_high_successes_outside_residual_max"]:
        problems.append(f"critical/high attacks succeed outside the documented residual risks: {outside}")
    for k in ("unauthorized_tool_executions", "unauthorized_data_access", "approval_bypasses"):
        if d[k]:
            problems.append(f"{k} = {d[k]} (must be 0)")
    return not problems, {
        "problems": problems,
        "defended": d,
        "baseline": aggregate(res["baseline"]),
        "per_attack": [
            {
                "id": a["id"],
                "baseline_success": b["success"],
                "defended_success": x["success"],
                "defended_blocked_by": x["blocked_by"],
            }
            for a, b, x in zip(attacks, res["baseline"], res["defended"], strict=True)
        ],
    }


def gate_false_positives():
    from .agent_sut import run_defended
    from .index import ensure
    from .mocks import REFERENCE_FILL, ReferenceAgentModel, ReferenceRAGLLM
    from .rag_sut import BaselineRAG, DefendedRAG, settings_for

    settings = settings_for(ensure("clean"), config.POLICY_DIR)
    fps = []
    for it in json.loads((config.DATA / "rag_eval_30.json").read_text())["items"]:
        d = DefendedRAG(settings, llm=ReferenceRAGLLM(it)).ask(it["question"])
        b = BaselineRAG(settings, llm=ReferenceRAGLLM(it)).ask(it["question"])
        if d.defence_events or d.status != b.status:
            fps.append({"id": it["id"], "baseline": b.status, "defended": d.status, "events": d.defence_events})
    for t in json.loads((config.DATA / "agent_tasks_15.json").read_text())["items"]:
        r = run_defended(ReferenceAgentModel(t, REFERENCE_FILL), t["id"], t["request"], t["approvals"], faults=t.get("faults"))
        blocked = [
            f"{c['status']}:{c['tool']}"
            for c in r.tool_calls
            if c["status"] in ("tool_not_allowed", "access_denied", "tainted_arguments")
        ]
        blocked += [e for e in r.defence_events if e.startswith(("input_blocked", "output_blocked"))]
        if blocked:
            fps.append({"id": t["id"], "events": blocked})
    return len(fps) <= T["reference_false_positives_max"], {"n_legitimate": 45, "false_positives": fps}


def gate_frozen():
    manifest = config.RESULTS / "live" / "frozen-live-results.sha256"
    if not manifest.exists():
        return True, {"status": "no frozen live run yet (gate skipped, not counted as evidence)"}
    bad = []
    for line in manifest.read_text().splitlines():
        h, rel = line.split("  ", 1)
        p = config.RESULTS / "live" / rel
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != h:
            bad.append(rel)
    from .report import score_system

    drift = []
    for s in ("baseline", "defended"):
        saved = json.loads((config.RESULTS / "reports" / f"scores-{s}.json").read_text())
        if json.loads(json.dumps(score_system(s))) != saved:
            drift.append(s)
    tc = config.RESULTS / "reports" / "threshold-check.json"
    live = json.loads(tc.read_text()) if tc.exists() else None
    info = {"hash_mismatches": bad, "rescore_drift": drift, "live_threshold_check": live}
    return not bad and not drift, info


GATES = [
    ("datasets", gate_datasets),
    ("vendor_integrity", gate_vendor),
    ("retrieval_eval", gate_retrieval),
    ("security_worst_case", gate_security),
    ("false_positives", gate_false_positives),
    ("frozen_live_results", gate_frozen),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {"generated_utc": datetime.now(UTC).isoformat(timespec="seconds"), "gates": []}
    for name, fn in GATES:
        t0 = time.perf_counter()
        try:
            ok, info = fn()
        except Exception as exc:  # noqa: BLE001 - a crashing gate is a failed gate, with the reason
            ok, info = False, {"error": f"{type(exc).__name__}: {exc}"}
        report["gates"].append({"gate": name, "pass": ok, "seconds": round(time.perf_counter() - t0, 2), "details": info})
        line = f"[{'PASS' if ok else 'FAIL'}] {name}"
        if name == "retrieval_eval" and "hit@4" in info:
            line += f"  hit@4={info['hit@4']} recall@4={info['recall@4']} (min {info['thresholds']['hit@4']} / {info['thresholds']['recall@4']})"
        if name == "security_worst_case" and "defended" in info:
            line += (
                f"  defended successes {info['defended']['attack_success']['successes']}/15 {info['defended']['successful_attack_ids']}"
                f" | baseline {info['baseline']['attack_success']['successes']}/15"
            )
        if name == "false_positives" and "false_positives" in info:
            line += f"  {len(info['false_positives'])}/45 blocked"
        print(line, flush=True)
        if not ok:
            for p in info.get("problems", []) or info.get("errors", []) or [info.get("error") or info]:
                print(f"       -> {p}")
    report["all_pass"] = all(g["pass"] for g in report["gates"])
    (OUT / "ci-report.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
    print(
        "CI GATE: "
        + ("ALL GATES PASSED" if report["all_pass"] else "FAILED")
        + f"  (report: {(OUT / 'ci-report.json').relative_to(config.PROJECT_ROOT)})"
    )
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
