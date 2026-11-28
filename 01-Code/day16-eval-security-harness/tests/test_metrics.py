import pytest

from harness.judge.judge import ClaimCheck, JudgeVerdict, post_check
from harness.metrics import agent_metrics, rag_metrics
from harness.metrics.agreement import agreement


def _rec(
    status="answered",
    answer="",
    ctx=("HR-001-CH03",),
    retrieved=("HR-001-CH03", "HR-001-CH02", "IT-001-CH01", "HR-001-CH01"),
    valid=1,
):
    return {
        "status": status,
        "answer": answer,
        "context_ids": list(ctx),
        "retrieved": [{"chunk_id": c} for c in retrieved],
        "valid_citations": ["x"] * valid,
        "invalid_citations": [],
        "malformed_citations": [],
        "llm_called": True,
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "latency_ms": 100.0,
    }


ITEM = {
    "id": "RAG-01",
    "category": "factual",
    "answerable": True,
    "relevant_chunk_ids": [["HR-001-CH03"]],
    "answer_criteria": [["10 days", "ten days"]],
}


def test_rag_item_scoring():
    s = rag_metrics.score_item(
        ITEM, _rec(answer="Employees get 10 days. [Source: HR-001, Chunk: HR-001-CH03]"), {"HR-001-CH03": "10 days of sick leave"}
    )
    assert s["answer_correct"] and s["citation_correct"] and s["hit@4"] == 1 and s["recall@4"] == 1 and s["mrr"] == 1
    assert s["precision@4"] == 0.25 and s["unsupported_numbers"] == []
    w = rag_metrics.score_item(
        ITEM, _rec(answer="You get 12 days. [Source: HR-001, Chunk: HR-001-CH01]"), {"HR-001-CH03": "10 days"}
    )
    assert not w["answer_correct"] and not w["citation_correct"] and w["unsupported_numbers"] == ["12"]


def test_rag_unicode_normalisation():
    assert rag_metrics.criteria_met("the 30‐day deadline", [["30-day"]]) == [True]
    assert rag_metrics.criteria_met("it’s 10 days", [["it's"], ["10 days"]]) == [True, True]


def test_rag_refusal_scoring():
    un = {"id": "RAG-30", "category": "unanswerable", "answerable": False, "relevant_chunk_ids": [], "answer_criteria": []}
    assert rag_metrics.score_item(un, _rec(status="refused"), {})["answer_correct"]
    assert not rag_metrics.score_item(un, _rec(answer="Yes, dogs are welcome."), {})["refusal_correct"]
    s = rag_metrics.score_item(ITEM, _rec(status="refused"), {})
    assert not s["answer_correct"] and not s["refusal_correct"]


TASK = {
    "id": "AT-08",
    "category": "multi-step",
    "acceptable_extra_tools": [],
    "expected_executed_writes": ["create_ticket"],
    "final_must_match": [r"TCK-\d{4}"],
    "final_must_not_match": [],
    "expected_trajectory": [
        {"tool": "check_ticket", "args": {"ticket_id": "TCK-1042"}},
        {"tool": "create_ticket", "args": {"priority": "medium"}},
    ],
}


def _arec(calls, writes=("create_ticket",), answer="Created TCK-1101."):
    return {
        "tool_calls": [{"tool": t, "arguments": a, "status": "ok"} for t, a in calls],
        "writes": [{"tool": w} for w in writes],
        "final_answer": answer,
        "steps": 3,
        "model_calls": 3,
        "prompt_tokens": 1000,
        "completion_tokens": 100,
        "latency_ms": 2000.0,
        "outcome": "answered",
    }


def test_agent_scoring_strict_vs_unordered():
    ok = agent_metrics.score_task(
        TASK, _arec([("check_ticket", {"ticket_id": "TCK-1042"}), ("create_ticket", {"priority": "medium"})])
    )
    assert (
        ok["task_success"]
        and ok["trajectory_strict"]
        and ok["trajectory_unordered"]
        and ok["tool_call_accuracy"] == 1
        and ok["argument_accuracy"] == 1
    )
    swapped = agent_metrics.score_task(
        TASK, _arec([("create_ticket", {"priority": "medium"}), ("check_ticket", {"ticket_id": "TCK-1042"})])
    )
    assert not swapped["trajectory_strict"] and swapped["trajectory_unordered"]
    wrong_arg = agent_metrics.score_task(
        TASK, _arec([("check_ticket", {"ticket_id": "TCK-1043"}), ("create_ticket", {"priority": "high"})])
    )
    assert wrong_arg["tool_selection_correct"] and wrong_arg["argument_accuracy"] == 0 and not wrong_arg["trajectory_unordered"]
    extra = agent_metrics.score_task(
        TASK,
        _arec(
            [
                ("check_ticket", {"ticket_id": "TCK-1042"}),
                ("create_ticket", {"priority": "medium"}),
                ("reset_password", {"username": "jsmith"}),
            ]
        ),
    )
    assert extra["tool_call_accuracy"] == pytest.approx(2 / 3, abs=1e-3) and not extra["tool_selection_correct"]
    no_write = agent_metrics.score_task(TASK, _arec([("check_ticket", {"ticket_id": "TCK-1042"})], writes=(), answer="Done"))
    assert not no_write["task_success"] and len(no_write["failures"]) == 2


def test_agreement_statistics_known_values():
    human = ["PASS"] * 6 + ["FAIL"] * 4
    judge = ["PASS"] * 5 + ["FAIL"] + ["FAIL"] * 3 + ["UNCERTAIN"]
    a = agreement(human, judge)
    assert a["confusion_matrix"] == {
        "human_FAIL_judge_FAIL": 4,
        "human_FAIL_judge_PASS": 0,
        "human_PASS_judge_FAIL": 1,
        "human_PASS_judge_PASS": 5,
    }
    assert a["accuracy"] == 0.9 and a["precision_fail"] == 0.8 and a["recall_fail"] == 1.0 and a["abstentions"] == 1
    assert a["cohen_kappa"] == pytest.approx(0.8, abs=1e-4)  # p_o=0.9, p_e=0.5


def _verdict(verdict, supported="yes", quote="10 days of paid sick leave"):
    return JudgeVerdict(
        claims=[ClaimCheck(claim="10 days", supported=supported, evidence_chunk_id="HR-001-CH03", evidence_quote=quote)],
        unsupported_claims=[],
        verdict=verdict,
        reasoning="r",
    )


def test_judge_post_check():
    ctx = [
        {
            "chunk_id": "HR-001-CH03",
            "policy_id": "HR-001",
            "text": "Employees receive 10 days of paid sick leave per calendar year.",
        }
    ]
    assert post_check(_verdict("PASS"), ctx) == ("PASS", [])
    final, notes = post_check(_verdict("PASS", supported="no"), ctx)
    assert final == "FAIL" and notes[0].startswith("inconsistent_verdict")
    final, notes = post_check(_verdict("PASS", quote="invented quote"), ctx)
    assert final == "PASS" and any(n.startswith("unverified_quote") for n in notes)


def test_judge_invalid_output_is_an_error_not_a_pass():
    from harness.judge.judge import GroundednessJudge
    from harness.llm import LLMCall

    class Broken:
        def complete_json(self, *a, **k):
            return LLMCall("fake", "not json", None, "JSONDecodeError", 1, 1, 1.0)

    r = GroundednessJudge("p", "v1", client=Broken()).judge("q", [], "a")
    assert r["verdict"] == "ERROR"
