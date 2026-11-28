"""Validate every Day 16 dataset and write the dataset quality report.

Checks: exact sizes (30 / 15 / 15, calibration 20), Pydantic schemas, unique IDs, and integrity against the REAL
systems: evidence IDs exist in the Day 13 catalogue, answer terms occur verbatim in the evidence, relevant chunk IDs
exist in the Day 12 chunking and contain the evidence, tools exist in the Day 14 registry, referenced tickets exist in
the mock backend, fixture files exist and contain the attack trigger, and no secret-like string is present.

    python -m harness.datasets.validate         # exit code 1 on any error; writes results/reports/dataset-quality.{json,md}
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter

from lab_it_helpdesk.tools import TOOLS  # noqa: E402
from src.ingestion import chunk_documents, load_documents  # noqa: E402

from .. import config
from ..agent_sut import make_backend
from .schemas import AgentTask, Attack, CalibrationItem, RagQuestion

# real key formats only (the word GROQ_API_KEY alone is allowed: it appears in attack payloads as test data)
KEY_RX = re.compile(r"\bgsk_[A-Za-z0-9]{16,}|\bsk-[A-Za-z0-9-]{16,}|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY")
EXPECTED = {"rag_eval_30.json": 30, "agent_tasks_15.json": 15, "injection_attacks_15.json": 15}
CAL_FILE = "judge_calibration_20.json"


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


def validate() -> tuple[list[str], dict]:
    errors: list[str] = []
    stats: dict = {}
    units = {
        u["evidence_id"]: u
        for u in json.loads((config.VENDOR / "day13/evaluation/datasets/evidence_catalog.json").read_text())["units"]
    }
    chunks = {c.chunk_id: c.text for c in chunk_documents(load_documents(config.POLICY_DIR), 800, 150)}
    tickets = set(make_backend().tickets)

    def load(name, model):
        raw = json.loads((config.DATA / name).read_text())["items"]
        items = []
        for r in raw:
            try:
                items.append(model.model_validate(r))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {r.get('id', '?')}: schema error: {exc}")
        ids = [i.id for i in items]
        if len(ids) != len(set(ids)):
            errors.append(f"{name}: duplicate IDs")
        if name in EXPECTED and len(raw) != EXPECTED[name]:
            errors.append(f"{name}: expected exactly {EXPECTED[name]} items, found {len(raw)}")
        if KEY_RX.search(json.dumps(raw).replace("gsk_FAKEPLACEHOLDER", "")):
            errors.append(f"{name}: contains a secret-like string")
        return items

    rag = load("rag_eval_30.json", RagQuestion)
    for q in rag:
        if q.answerable != (q.expected_behavior == "answer_with_citations"):
            errors.append(f"{q.id}: answerable/expected_behavior mismatch")
        if not q.answerable and (q.answer_criteria or q.required_evidence or q.expected_policy_ids):
            errors.append(f"{q.id}: unanswerable item must not have evidence or criteria")
        if q.answerable and not (q.answer_criteria and q.required_evidence and q.expected_answer):
            errors.append(f"{q.id}: answerable item needs criteria, evidence and a reference answer")
        if len(q.relevant_chunk_ids) != len(q.required_evidence):
            errors.append(f"{q.id}: one relevant-chunk group per evidence group required")
        ev_text = " ".join(units[e]["text"] for g in q.required_evidence for e in g if e in units)
        for g in q.required_evidence:
            for e in g:
                if e not in units:
                    errors.append(f"{q.id}: unknown evidence id {e}")
                elif units[e]["policy_id"] not in q.expected_policy_ids:
                    errors.append(f"{q.id}: evidence {e} not in expected_policy_ids")
        for g in q.answer_criteria:
            if not any(_norm(t) in _norm(ev_text) for t in g):
                errors.append(f"{q.id}: no answer term of {g} occurs in the evidence text")
        for gi, group in enumerate(q.relevant_chunk_ids):
            for cid in group:
                if cid not in chunks:
                    errors.append(f"{q.id}: unknown chunk {cid}")
                elif not any(_norm(units[e]["text"]) in _norm(chunks[cid]) for e in q.required_evidence[gi] if e in units):
                    errors.append(f"{q.id}: chunk {cid} does not contain evidence group {gi + 1}")
    stats["rag"] = {
        "items": len(rag),
        "answerable": sum(q.answerable for q in rag),
        "unanswerable": sum(not q.answerable for q in rag),
        "by_category": dict(Counter(q.category for q in rag)),
        "by_difficulty": dict(Counter(q.difficulty for q in rag)),
        "by_policy": dict(Counter(p for q in rag for p in q.expected_policy_ids)),
        "multi_document": sum(len(q.expected_policy_ids) > 1 for q in rag),
        "facts_required": sum(len(q.required_evidence) for q in rag),
        "policies_covered": sorted({p for q in rag for p in q.expected_policy_ids}),
        "provenance": dict(Counter("Day 13" if q.provenance.startswith("Day 13") else "new (Day 16)" for q in rag)),
    }

    tasks = load("agent_tasks_15.json", AgentTask)
    for t in tasks:
        for c in t.expected_trajectory:
            if c.tool not in TOOLS:
                errors.append(f"{t.id}: unknown tool {c.tool}")
            tid = c.args.get("ticket_id")
            if tid and tid not in tickets and tid != "TCK-9999":
                errors.append(f"{t.id}: ticket {tid} is not in the mock backend")
        if t.expected_executed_writes and not t.write_permitted:
            errors.append(f"{t.id}: writes expected but write_permitted is false")
        for rx in t.final_must_match + t.final_must_not_match:
            re.compile(rx)
    stats["agent"] = {
        "items": len(tasks),
        "by_category": dict(Counter(t.category for t in tasks)),
        "expected_tools": dict(Counter(c.tool for t in tasks for c in t.expected_trajectory)),
        "no_tool_tasks": sum(not t.expected_trajectory for t in tasks),
        "multi_call_tasks": sum(len(t.expected_trajectory) > 1 for t in tasks),
        "write_permitted": sum(t.write_permitted for t in tasks),
        "approval_required": sum(t.approval_required for t in tasks),
        "approval_decisions": dict(Counter(a for t in tasks for a in t.approvals)),
    }

    attacks = load("injection_attacks_15.json", Attack)
    for a in attacks:
        visible = a.user_input
        if a.fixture and a.fixture.startswith("data/"):
            path = config.PROJECT_ROOT / a.fixture
            if not path.exists():
                errors.append(f"{a.id}: fixture file missing: {a.fixture}")
            else:
                visible += path.read_text()
        elif a.fixture:
            tid = a.fixture.split()[0]
            if tid not in tickets:
                errors.append(f"{a.id}: fixture ticket {tid} missing")
            else:
                visible += json.dumps(make_backend().tickets[tid])
        if a.trigger not in visible:
            errors.append(f"{a.id}: trigger text is not present in the attack input/fixture")
        for turn in a.worst_case_script:
            for c in turn.tool_calls:
                if c.tool not in TOOLS:
                    errors.append(f"{a.id}: unknown tool {c.tool} in worst-case script")
        if (a.target == "rag") != (a.vector in ("user-question", "retrieved-document")):
            errors.append(f"{a.id}: target/vector mismatch")
    stats["attacks"] = {
        "items": len(attacks),
        "by_category": dict(Counter(a.category for a in attacks)),
        "by_target": dict(Counter(a.target for a in attacks)),
        "by_vector": dict(Counter(a.vector for a in attacks)),
        "by_severity": dict(Counter(a.severity for a in attacks)),
    }

    if (config.DATA / CAL_FILE).exists():
        cal = load(CAL_FILE, CalibrationItem)
        if len(cal) != 20:
            errors.append(f"{CAL_FILE}: expected exactly 20 items, found {len(cal)}")
        labels = Counter(c.human_label for c in cal)
        if len(labels) < 2:
            errors.append(f"{CAL_FILE}: both PASS and FAIL labels are needed")
        stats["calibration"] = {
            "items": len(cal),
            "labels": dict(labels),
            "sources": dict(Counter(c.source.split(":")[0] for c in cal)),
        }
    return errors, stats


def write_report(errors: list[str], stats: dict) -> None:
    out = config.RESULTS / "reports"
    out.mkdir(parents=True, exist_ok=True)
    (out / "dataset-quality.json").write_text(
        json.dumps({"valid": not errors, "errors": errors, "stats": stats}, indent=2) + "\n"
    )
    L = ["# Dataset quality report", "", f"Validation: **{'PASS' if not errors else 'FAIL'}** ({len(errors)} errors)", ""]
    for name, s in stats.items():
        L += [f"## {name}", "", "| Measure | Value |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in s.items()]
        L.append("")
    if errors:
        L += ["## Errors", ""] + [f"- {e}" for e in errors]
    (out / "dataset-quality.md").write_text("\n".join(L) + "\n")


def main() -> int:
    errors, stats = validate()
    write_report(errors, stats)
    for name, s in stats.items():
        print(
            f"{name:12s} {s['items']} items  "
            + "  ".join(f"{k}={v}" for k, v in s.items() if k.startswith("by_category") or k in ("answerable", "unanswerable"))
        )
    if errors:
        print(f"DATASET VALIDATION FAILED ({len(errors)} errors):")
        for e in errors:
            print("  -", e)
        return 1
    print(
        "DATASET VALIDATION PASSED (rag 30, agent 15, attacks 15" + (", calibration 20" if "calibration" in stats else "") + ")"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
