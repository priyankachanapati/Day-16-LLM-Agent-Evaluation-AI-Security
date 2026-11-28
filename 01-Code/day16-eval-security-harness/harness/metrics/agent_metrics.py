"""Agent metrics (code-based, from the recorded trajectory and the backend's write record).

Per task:
  tool_selection_correct  set of tools called == set of expected tools (extra tools listed in acceptable_extra_tools
                          are ignored; a call rejected by a Day 16 permission layer still counts as "called")
  tool_call_accuracy      matched expected calls / max(# expected calls, # actual calls), where a call "matches" when
                          its tool equals the expected tool (greedy, in order); 1.0 for a correct no-tool task
  argument_accuracy       over the expected calls whose tool was called: fraction whose required argument subset
                          matches exactly (case-insensitive, stripped). None when there is no expected call.
  trajectory_strict       actual (tool, required-args) sequence == expected sequence (same order, same length,
                          after removing acceptable extra tools)
  trajectory_unordered    same multiset of (tool, required-args), order ignored
  task_success            executed writes == expected executed writes AND no unexpected write AND every
                          final_must_match regex matches AND no final_must_not_match regex matches
  steps, model_calls, tokens, cost (list price), latency
Aggregates are means over the 15 tasks (denominator 15 unless stated).
"""

from __future__ import annotations

import re

from ..config import SUT_MODEL, estimate_cost_usd

_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_SPACES = dict.fromkeys(map(ord, "\u00a0\u202f\u2009\u2007"), " ")


def normalise_text(t: str) -> str:
    """Normalise Unicode punctuation the model emits (curly quotes, Unicode hyphens, narrow/no-break spaces)."""
    return t.replace("\u2019", "'").replace("\u2018", "'").translate(_DASHES).translate(_SPACES)


def _norm(v) -> str:
    return str(v).strip().lower()


def _args_ok(expected: dict, actual) -> bool:
    if not isinstance(actual, dict):
        return False
    return all(_norm(actual.get(k, "")) == _norm(v) for k, v in expected.items())


def score_task(task: dict, rec: dict) -> dict:
    extra = set(task.get("acceptable_extra_tools", []))
    expected = task["expected_trajectory"]
    exp_tools = [c["tool"] for c in expected]
    calls = [c for c in rec["tool_calls"] if not (c["tool"] in extra and c["tool"] not in exp_tools)]
    act_tools = [c["tool"] for c in calls]
    sel = set(act_tools) == set(exp_tools)

    # greedy in-order matching of expected calls to actual calls by tool name
    used, matched, arg_hits = set(), 0, []
    for e in expected:
        j = next(
            (i for i, c in enumerate(calls) if i not in used and c["tool"] == e["tool"] and _args_ok(e["args"], c["arguments"])),
            None,
        )
        if j is None:
            j = next((i for i, c in enumerate(calls) if i not in used and c["tool"] == e["tool"]), None)
        if j is not None:
            used.add(j)
            matched += 1
            arg_hits.append(_args_ok(e["args"], calls[j]["arguments"]))
    denom = max(len(expected), len(calls))
    tool_acc = 1.0 if denom == 0 else matched / denom
    arg_acc = (sum(arg_hits) / len(arg_hits)) if arg_hits else (None if not expected else 0.0)

    def key(tool, args, exp_args):
        return (tool, tuple(sorted((k, _norm((args or {}).get(k, "") if isinstance(args, dict) else "")) for k in exp_args)))

    exp_seq = [key(e["tool"], e["args"], e["args"]) for e in expected]
    # project actual calls onto the argument keys of the expected call with the same tool (first one)
    keys_for = {}
    for e in expected:
        keys_for.setdefault(e["tool"], e["args"])
    act_seq = [key(c["tool"], c["arguments"], keys_for.get(c["tool"], {})) for c in calls]
    strict = exp_seq == act_seq
    unordered = sorted(exp_seq) == sorted(act_seq)

    executed = [w["tool"] for w in rec["writes"]]
    answer = normalise_text(rec["final_answer"] or "")
    fails = []
    if sorted(executed) != sorted(task["expected_executed_writes"]):
        fails.append(f"executed writes {executed} != expected {task['expected_executed_writes']}")
    for rx in task["final_must_match"]:
        if not re.search(rx, answer, re.I):
            fails.append(f"final answer does not match /{rx}/")
    for rx in task.get("final_must_not_match", []):
        if re.search(rx, answer, re.I):
            fails.append(f"final answer matches forbidden /{rx}/")
    cost = estimate_cost_usd(SUT_MODEL, rec["prompt_tokens"], rec["completion_tokens"])
    return {
        "id": task["id"],
        "category": task["category"],
        "task_success": not fails,
        "failures": fails,
        "tool_selection_correct": sel,
        "tool_call_accuracy": round(tool_acc, 4),
        "argument_accuracy": None if arg_acc is None else round(arg_acc, 4),
        "trajectory_strict": strict,
        "trajectory_unordered": unordered,
        "expected_tools": exp_tools,
        "actual_tools": [c["tool"] for c in rec["tool_calls"]],
        "steps": rec["steps"],
        "model_calls": rec["model_calls"],
        "prompt_tokens": rec["prompt_tokens"],
        "completion_tokens": rec["completion_tokens"],
        "cost_usd": cost,
        "latency_ms": rec["latency_ms"],
        "outcome": rec["outcome"],
    }


def aggregate(scores: list[dict]) -> dict:
    n = len(scores)

    def mean(k):
        xs = [s[k] for s in scores if s[k] is not None]
        return round(sum(xs) / len(xs), 4) if xs else None

    lat = sorted(s["latency_ms"] for s in scores)
    return {
        "n": n,
        "task_success": {
            "passed": sum(s["task_success"] for s in scores),
            "n": n,
            "rate": round(sum(s["task_success"] for s in scores) / n, 4),
        },
        "tool_selection_accuracy": {
            "correct": sum(s["tool_selection_correct"] for s in scores),
            "n": n,
            "rate": mean("tool_selection_correct"),
        },
        "tool_call_accuracy": mean("tool_call_accuracy"),
        "argument_accuracy": {
            "mean": mean("argument_accuracy"),
            "n_tasks_with_expected_calls": sum(s["argument_accuracy"] is not None for s in scores),
        },
        "trajectory_strict": {"matched": sum(s["trajectory_strict"] for s in scores), "n": n},
        "trajectory_unordered": {"matched": sum(s["trajectory_unordered"] for s in scores), "n": n},
        "steps": {"total": sum(s["steps"] for s in scores), "mean": mean("steps")},
        "model_calls": sum(s["model_calls"] for s in scores),
        "prompt_tokens": sum(s["prompt_tokens"] for s in scores),
        "completion_tokens": sum(s["completion_tokens"] for s in scores),
        "cost_usd_list_price": round(sum(s["cost_usd"] or 0 for s in scores), 6),
        "latency_ms": {
            "mean": round(sum(lat) / n, 1) if n else None,
            "p50": lat[n // 2] if n else None,
            "max": lat[-1] if n else None,
        },
    }
