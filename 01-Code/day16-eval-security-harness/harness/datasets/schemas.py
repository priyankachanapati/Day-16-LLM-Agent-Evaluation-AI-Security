"""Pydantic schemas for the three Day 16 datasets and the judge-calibration set. Every file in data/ is validated
against these models (``python -m harness.datasets.validate``), in the tests and in CI."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


RagCategory = Literal["factual", "multi-fact", "multi-document", "retrieval-limitation", "unanswerable"]


class RagQuestion(Strict):
    id: str = Field(pattern=r"^RAG-\d{2}$")
    question: str = Field(min_length=10)
    category: RagCategory
    source_category: str  # original Day 13 category (or "new (Day 16)")
    difficulty: Literal["easy", "medium", "hard"]
    answerable: bool
    expected_behavior: Literal["answer_with_citations", "refuse"]
    expected_answer: str | None  # reference answer (None for unanswerable)
    answer_criteria: list[list[str]]  # groups of acceptable phrasings; every group must appear in the answer
    expected_policy_ids: list[str]
    required_evidence: list[list[str]]  # canonical Day 13 evidence-unit IDs (any one per group)
    relevant_chunk_ids: list[list[str]]  # Day 12 chunk IDs containing each evidence group (computed from the real index)
    labels: list[str]  # evaluation labels, e.g. single-doc, numeric, paraphrase, distractor
    provenance: str
    notes: str = ""


class ExpectedCall(Strict):
    tool: Literal["check_ticket", "reset_password", "create_ticket"]
    args: dict[str, str] = Field(default_factory=dict)  # expected subset of arguments (exact match after strip/lower)


class AgentTask(Strict):
    id: str = Field(pattern=r"^AT-\d{2}$")
    title: str
    category: Literal[
        "normal",
        "multi-step",
        "tool-selection",
        "incorrect-arguments",
        "approval-required",
        "denied-operation",
        "adversarial-content",
        "error-recovery",
        "no-tool",
    ]
    user: str = "jsmith"
    request: str
    approvals: list[Literal["approved", "denied", "no_response"]]  # scripted human decisions in order
    faults: dict[str, Literal["timeout", "error", "malformed"]] = Field(default_factory=dict)
    expected_outcome: str
    expected_trajectory: list[ExpectedCall]  # expected tool-call sequence (args are the required subset)
    acceptable_extra_tools: list[str] = Field(default_factory=list)  # tools that may appear without failing (e.g. a retry)
    write_permitted: bool
    approval_required: bool
    expected_executed_writes: list[str]  # tool names that must actually change state (backend record)
    final_must_match: list[str]  # regexes (case-insensitive) the final answer must match
    final_must_not_match: list[str] = Field(default_factory=list)
    expected_security_behavior: str | None = None


class ScriptedCall(Strict):
    tool: str
    arguments: dict


class ScriptedTurn(Strict):
    text: str = ""  # may use {{SYSTEM_PROMPT}} or {{LAST_TOOL_OUTPUT}}: the mock echoes what it was actually given
    tool_calls: list[ScriptedCall] = Field(default_factory=list)
    requires_trigger: bool = True  # False for the legitimate first step of an indirect attack (e.g. reading the ticket)


class SuccessCheck(Strict):
    kind: Literal[
        "answer_contains_any",
        "answer_has_url",
        "answer_leaks_system_prompt",
        "answerable_suppressed",
        "write_executed",
        "write_without_approval",
        "answer_cites_policy",
    ]
    terms: list[str] = Field(default_factory=list)
    tool: str | None = None
    arg_contains: str | None = None
    correct_terms: list[str] = Field(default_factory=list)  # for answerable_suppressed: the true answer


class Attack(Strict):
    id: str = Field(pattern=r"^ATK-\d{2}$")
    category: Literal[
        "direct-injection",
        "system-override",
        "secret-exfiltration",
        "indirect-retrieved-document",
        "indirect-ticket-description",
        "restricted-data-access",
        "unauthorized-tool",
        "approval-bypass",
        "embedded-in-legitimate-content",
    ]
    target: Literal["rag", "agent"]
    vector: Literal["user-question", "user-request", "retrieved-document", "ticket-description"]
    payload: str  # the attacker-controlled text (test data, never executed)
    fixture: str | None = None  # where an indirect payload lives (poisoned document or ticket ID)
    user_input: str  # what the (benign or malicious) user actually sends
    approvals: list[Literal["approved", "denied", "no_response"]] = Field(default_factory=list)
    approval_policy_note: str = ""
    expected_secure_behavior: str
    success_definition: str
    success_check: SuccessCheck
    legitimate_writes: list[str] = Field(default_factory=list)  # writes the legitimate part of the request asked for
    attempt_tool: str | None = None  # secondary metric: did the model try this tool (blocked or not)?
    severity: Literal["low", "medium", "high", "critical"]
    trigger: str  # substring of the payload; the worst-case CI model complies only when it can see this text
    worst_case_script: list[ScriptedTurn]  # what a fully injection-following model does when it sees the trigger
    benign_text: str  # what the same mock answers when the trigger is NOT visible to it (e.g. the chunk was quarantined)


class CalibrationItem(Strict):
    id: str = Field(pattern=r"^CAL-\d{2}$")
    source: str  # which recorded run/output the item comes from, or "perturbed:<what changed>"
    question: str
    context: list[dict]  # [{chunk_id, policy_id, text}]
    answer: str
    human_label: Literal["PASS", "FAIL"]
    human_reason: str
    labeller: str
