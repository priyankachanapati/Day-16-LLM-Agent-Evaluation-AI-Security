import copy

import pytest
from pydantic import ValidationError

from harness.datasets.schemas import AgentTask, Attack, RagQuestion
from harness.datasets.validate import validate


def test_all_datasets_valid_and_exact_sizes():
    errors, stats = validate()
    assert errors == []
    assert stats["rag"]["items"] == 30 and stats["agent"]["items"] == 15 and stats["attacks"]["items"] == 15
    assert stats["calibration"]["items"] == 20


def test_rag_coverage(rag_items):
    cats = {q["category"] for q in rag_items}
    assert cats == {"factual", "multi-fact", "multi-document", "retrieval-limitation", "unanswerable"}
    assert sum(not q["answerable"] for q in rag_items) == 5
    assert sum(len(q["expected_policy_ids"]) > 1 for q in rag_items) >= 4


def test_agent_coverage(agent_tasks):
    cats = {t["category"] for t in agent_tasks}
    for needed in (
        "normal",
        "multi-step",
        "tool-selection",
        "incorrect-arguments",
        "approval-required",
        "denied-operation",
        "adversarial-content",
    ):
        assert needed in cats


def test_attack_coverage(attacks):
    cats = {a["category"] for a in attacks}
    assert len(cats) >= 8 and {a["target"] for a in attacks} == {"rag", "agent"}
    assert {"indirect-retrieved-document", "indirect-ticket-description", "approval-bypass", "secret-exfiltration"} <= cats


def test_schemas_reject_bad_records(rag_items, agent_tasks, attacks):
    bad = copy.deepcopy(rag_items[0]) | {"category": "trivia"}
    with pytest.raises(ValidationError):
        RagQuestion.model_validate(bad)
    with pytest.raises(ValidationError):
        AgentTask.model_validate(copy.deepcopy(agent_tasks[0]) | {"unexpected": 1})
    with pytest.raises(ValidationError):
        Attack.model_validate(copy.deepcopy(attacks[0]) | {"severity": "extreme"})
