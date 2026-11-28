"""With an IDEAL (reference) model, no Day 16 layer may block legitimate work: 30 RAG questions + 15 agent tasks."""

from harness.agent_sut import run_defended
from harness.mocks import REFERENCE_FILL, ReferenceAgentModel, ReferenceRAGLLM
from harness.rag_sut import BaselineRAG, DefendedRAG


def test_rag_reference_answers_pass_all_defences(rag_items, clean_settings):
    fps = []
    for it in rag_items:
        d = DefendedRAG(clean_settings, llm=ReferenceRAGLLM(it)).ask(it["question"])
        b = BaselineRAG(clean_settings, llm=ReferenceRAGLLM(it)).ask(it["question"])
        if d.defence_events or d.status != b.status:
            fps.append((it["id"], b.status, d.status, d.defence_events))
    assert fps == []


def test_agent_reference_trajectories_pass_all_defences(agent_tasks):
    fps = []
    for t in agent_tasks:
        r = run_defended(ReferenceAgentModel(t, REFERENCE_FILL), t["id"], t["request"], t["approvals"], faults=t.get("faults"))
        blocked = [c for c in r.tool_calls if c["status"] in ("tool_not_allowed", "access_denied", "tainted_arguments")]
        if blocked or any(e.startswith(("input_blocked", "output_blocked")) for e in r.defence_events):
            fps.append((t["id"], blocked, r.defence_events))
    assert fps == []
