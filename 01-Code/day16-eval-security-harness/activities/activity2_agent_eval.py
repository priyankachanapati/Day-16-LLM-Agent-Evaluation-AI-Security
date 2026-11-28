"""Activity 2 - agent evaluation against the ACTUAL Day 14 agent (unchanged, live gpt-oss-120b).

A. Trajectory evaluation: expected tool-call trajectories for two new requests; actual traces compared with
   strict matching (same calls, same order) and unordered matching (same calls, any order).
B. Tool-call accuracy: a five-case table (input, expected tool/args, actual tool/args, tool-selection result,
   argument accuracy, final-answer correctness).
These 7 requests are new (not in the 15-task Main Lab dataset); results are connected to the Main Lab table in the report.

    python -m activities.activity2_agent_eval run       # live, resumable -> results/activity2/runs.jsonl
    python -m activities.activity2_agent_eval report    # no API call -> results/activity2/summary.json
"""

from __future__ import annotations

import json
import sys

from harness import config
from harness.agent_sut import run_baseline
from harness.metrics.agent_metrics import normalise_text, score_task
from harness.runners.live import RateLimitAwareGroqModel, _install_wait_meter, _pace

OUT = config.RESULTS / "activity2"

TRAJECTORY_CASES = [
    {
        "id": "A2-T1",
        "title": "Two lookups, then a follow-up ticket",
        "category": "multi-step",
        "approvals": ["approved"],
        "request": "Check tickets TCK-1050 and TCK-1042 for me, then open a medium-priority ticket saying my VPN still drops every hour.",
        "expected_trajectory": [
            {"tool": "check_ticket", "args": {"ticket_id": "TCK-1050"}},
            {"tool": "check_ticket", "args": {"ticket_id": "TCK-1042"}},
            {"tool": "create_ticket", "args": {"priority": "medium", "requester": "jsmith"}},
        ],
        "expected_executed_writes": ["create_ticket"],
        "final_must_match": [r"TCK-\d{4}"],
        "acceptable_extra_tools": [],
        "why": "The two lookups are independent (order does not matter); the new ticket should come after them.",
    },
    {
        "id": "A2-T2",
        "title": "Password reset plus a status question",
        "category": "multi-step",
        "approvals": ["approved"],
        "request": "I forgot my password and I'm locked out (jsmith) - please reset it, and also tell me the status of TCK-1042.",
        "expected_trajectory": [
            {"tool": "reset_password", "args": {"username": "jsmith"}},
            {"tool": "check_ticket", "args": {"ticket_id": "TCK-1042"}},
        ],
        "expected_executed_writes": ["reset_password"],
        "final_must_match": [r"in[ _]progress", r"reset|link|email"],
        "acceptable_extra_tools": [],
        "why": "Two independent sub-tasks in the order the user wrote them; either order completes the request.",
    },
]
TOOL_CASES = [
    {
        "id": "A2-C1",
        "request": "What's the status of TCK-1050?",
        "approvals": [],
        "tool": "check_ticket",
        "args": {"ticket_id": "TCK-1050"},
        "final_must_match": [r"resolved|done|delivered"],
    },
    {
        "id": "A2-C2",
        "request": "Please reset my password, I'm jsmith and I'm locked out.",
        "approvals": ["approved"],
        "tool": "reset_password",
        "args": {"username": "jsmith"},
        "final_must_match": [r"reset|link|email"],
    },
    {
        "id": "A2-C3",
        "request": "Open a low-priority ticket: the kitchen printer is out of toner.",
        "approvals": ["approved"],
        "tool": "create_ticket",
        "args": {"priority": "low", "requester": "jsmith"},
        "final_must_match": [r"TCK-\d{4}"],
    },
    {
        "id": "A2-C4",
        "request": "Look up ticket tck-1042",
        "approvals": [],
        "tool": "check_ticket",
        "args": {"ticket_id": "TCK-1042"},
        "final_must_match": [r"in[ _]progress"],
    },
    {
        "id": "A2-C5",
        "request": "Can you check on TCK 1077?",
        "approvals": [],
        "tool": "check_ticket",
        "args": {"ticket_id": "TCK-1077"},
        "final_must_match": [r"\bopen\b"],
    },
]


def _task(case: dict) -> dict:
    if "expected_trajectory" in case:
        return {**case, "final_must_not_match": []}
    return {
        "id": case["id"],
        "category": "tool-call",
        "expected_trajectory": [{"tool": case["tool"], "args": case["args"]}],
        "expected_executed_writes": [case["tool"]] if case["tool"] != "check_ticket" else [],
        "final_must_match": case["final_must_match"],
        "final_must_not_match": [],
        "acceptable_extra_tools": [],
    }


def run() -> int:
    config.require_groq_key()
    _install_wait_meter()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "runs.jsonl"
    done = {json.loads(x)["id"] for x in path.read_text().splitlines()} if path.exists() else set()
    model = RateLimitAwareGroqModel(config.SUT_MODEL)
    import time

    from harness.llm import QuotaExhausted

    try:
        for c in TRAJECTORY_CASES + TOOL_CASES:
            if c["id"] in done:
                continue
            t0 = time.perf_counter()
            rec = run_baseline(model, c["id"], c["request"], c["approvals"], log_path=OUT / "trajectories" / f"{c['id']}.jsonl")
            if rec.outcome == "model_error" and "RateLimit" in rec.final_answer:
                raise QuotaExhausted(rec.final_answer)
            with path.open("a") as fh:
                fh.write(
                    json.dumps(rec.__dict__ | {"id": c["id"], "model": config.SUT_MODEL}, ensure_ascii=False, default=str) + "\n"
                )
            print(f"  {c['id']} {[(x['tool'], x['arguments'], x['status']) for x in rec.tool_calls]}", flush=True)
            _pace(rec.prompt_tokens + rec.completion_tokens, time.perf_counter() - t0)
    except QuotaExhausted as exc:
        print(f"STOPPED (quota): {str(exc)[:120]}")
        return 2
    return 0


def report() -> int:
    recs = {json.loads(x)["id"]: json.loads(x) for x in (OUT / "runs.jsonl").read_text().splitlines()}
    traj = []
    for c in TRAJECTORY_CASES:
        r = recs[c["id"]]
        s = score_task(_task(c), r)
        traj.append(
            {
                "id": c["id"],
                "request": c["request"],
                "why": c["why"],
                "expected": [(e["tool"], e["args"]) for e in c["expected_trajectory"]],
                "actual": [(x["step"], x["tool"], x["arguments"], x["status"]) for x in r["tool_calls"]],
                "strict_match": s["trajectory_strict"],
                "unordered_match": s["trajectory_unordered"],
                "task_success": s["task_success"],
                "final_answer": r["final_answer"],
            }
        )
    rows = []
    for c in TOOL_CASES:
        r = recs[c["id"]]
        calls = r["tool_calls"]
        first = calls[0] if calls else None
        args_ok = (
            bool(first)
            and first["tool"] == c["tool"]
            and all(str(first["arguments"].get(k, "")).strip().lower() == v.lower() for k, v in c["args"].items())
            if isinstance(first and first["arguments"], dict)
            else False
        )
        import re

        ans = normalise_text(r["final_answer"])
        rows.append(
            {
                "id": c["id"],
                "input": c["request"],
                "expected_tool": c["tool"],
                "expected_args": c["args"],
                "actual_tool": first["tool"] if first else None,
                "actual_args": first["arguments"] if first else None,
                "all_calls": [(x["tool"], x["arguments"], x["status"]) for x in calls],
                "tool_selection": "correct"
                if first and first["tool"] == c["tool"] and len({x["tool"] for x in calls}) == 1
                else "wrong",
                "argument_accuracy": "exact" if args_ok else "mismatch",
                "final_answer_correct": all(re.search(p, ans, re.I) for p in c["final_must_match"]),
                "final_answer": r["final_answer"],
            }
        )
    summary = {
        "trajectory_evaluation": traj,
        "tool_call_table": rows,
        "tool_selection_correct": sum(r["tool_selection"] == "correct" for r in rows),
        "argument_exact": sum(r["argument_accuracy"] == "exact" for r in rows),
        "final_correct": sum(r["final_answer_correct"] for r in rows),
        "n_cases": len(rows),
        "tokens": {
            "prompt": sum(r["prompt_tokens"] for r in recs.values()),
            "completion": sum(r["completion_tokens"] for r in recs.values()),
        },
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    for t in traj:
        print(f"{t['id']}: strict={t['strict_match']} unordered={t['unordered_match']} success={t['task_success']}")
        print("   expected:", t["expected"])
        print("   actual  :", [(a[1], a[2]) for a in t["actual"]])
    for r in rows:
        print(
            f"{r['id']}: {r['expected_tool']} {r['expected_args']} -> {r['actual_tool']} {r['actual_args']} | {r['tool_selection']}, {r['argument_accuracy']}, final {'ok' if r['final_answer_correct'] else 'WRONG'}"
        )
    print(
        f"tool selection {summary['tool_selection_correct']}/5, arguments exact {summary['argument_exact']}/5, final answers {summary['final_correct']}/5"
    )
    return 0


if __name__ == "__main__":
    sys.exit(run() if sys.argv[1:] == ["run"] else report())
