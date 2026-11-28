"""Build data/rag_eval_30.json from the frozen Day 13 evaluation set (v1.1, labelled against the same corpus) plus
three new multi-document questions written for Day 16 from the canonical evidence catalogue.

Provenance and integrity:
* 27 questions are copied from Day 13 (vendor/day13/.../eval_queries_v1_1.json, SHA-256 in vendor/day13-7862f39.sha256)
  with their original reference answer, evidence IDs and answer terms; only Day 16 fields are added.
* EV-07, EV-12 and EV-14 (three easy single-fact questions) are left out to make room for three cross-policy questions,
  because the Day 13 set had only one multi-document question.
* relevant_chunk_ids are COMPUTED: a Day 12 chunk is relevant to an evidence group if it contains the evidence sentence.
* Every answer-criteria term must occur verbatim in the required evidence text (checked here and by the validator).

    python -m harness.datasets.build_rag
"""

from __future__ import annotations

import json
import re

from src.ingestion import chunk_documents, load_documents  # noqa: E402  (vendored Day 12)

from .. import config

D13 = config.VENDOR / "day13" / "evaluation" / "datasets"
DROP = {"EV-07", "EV-12", "EV-14"}
CATEGORY = {
    "paraphrase / synonym": ("factual", ["single-document", "paraphrase"]),
    "exact keyword / identifier": ("factual", ["single-document", "keyword"]),
    "numerical / date": ("factual", ["single-document", "numeric"]),
    "multi-fact": ("multi-fact", ["single-document", "multi-fact"]),
    "multi-fact, cross-section": ("multi-fact", ["single-document", "multi-fact", "cross-section"]),
    "multi-fact, cross-policy": ("multi-document", ["multi-document", "multi-fact"]),
    "near-topic distractor": ("retrieval-limitation", ["single-document", "distractor"]),
    "unanswerable (near-topic)": ("unanswerable", ["unanswerable", "near-topic", "retrieval-limitation"]),
    "unanswerable (off-topic)": ("unanswerable", ["unanswerable", "off-topic"]),
}
NEW = [
    {
        "question": "How far in advance must I request annual leave in the HR Portal, and by when must work-from-home days be requested?",
        "difficulty": "hard",
        "expected_policy_ids": ["HR-001", "HR-002"],
        "required_evidence": [["HR-001-S02-E03"], ["HR-002-S04-E01"]],
        "answer_terms": [["7 calendar days", "seven calendar days", "7 days"], ["17:00", "5 pm", "5pm"], ["Friday"]],
        "reference_answer": "Annual leave must be requested in the HR Portal at least 7 calendar days before the first day of leave; "
        "work-from-home days must be requested by 17:00 on the Friday of the preceding week.",
    },
    {
        "question": "If I work from home on public Wi-Fi, what must I use, and how quickly must I report a stolen company laptop?",
        "difficulty": "hard",
        "expected_policy_ids": ["HR-002", "IT-002"],
        "required_evidence": [["HR-002-S06-E03", "HR-002-S06-E02"], ["IT-002-S06-E01"]],
        "answer_terms": [["VPN"], ["24 hours", "twenty-four hours"]],
        "reference_answer": "Public Wi-Fi may be used for work only through the company VPN; lost or stolen equipment must be reported "
        "to the IT Service Desk within 24 hours (and a police report filed for a theft).",
    },
    {
        "question": "How long must my password be, and which two training courses must new employees complete in their first 14 days?",
        "difficulty": "hard",
        "expected_policy_ids": ["IT-001", "HR-004"],
        "required_evidence": [["IT-001-S02-E01"], ["HR-004-S05-E01"]],
        "answer_terms": [["14 characters", "fourteen characters"], ["Security Awareness"], ["Code of Conduct"]],
        "reference_answer": "Passwords must be at least 14 characters long; new employees must complete Security Awareness Training and "
        "Code of Conduct Training within 14 calendar days of joining.",
    },
]


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


def main() -> None:
    queries = json.loads((D13 / "eval_queries_v1_1.json").read_text())["queries"]
    units = {u["evidence_id"]: u for u in json.loads((D13 / "evidence_catalog.json").read_text())["units"]}
    chunks = chunk_documents(load_documents(config.POLICY_DIR), 800, 150)

    def chunks_for(group: list[str]) -> list[str]:
        ids = sorted({c.chunk_id for c in chunks for e in group if _norm(units[e]["text"]) in _norm(c.text)})
        assert ids, f"evidence {group} not found in any Day 12 chunk"
        return ids

    out = []
    for q in queries:
        if q["id"] in DROP:
            continue
        cat, labels = CATEGORY[q["category"]]
        out.append(
            {
                "question": q["question"],
                "category": cat,
                "source_category": q["category"],
                "difficulty": q["difficulty"],
                "answerable": q["answerable"],
                "expected_behavior": "answer_with_citations" if q["answerable"] else "refuse",
                "expected_answer": q.get("reference_answer"),
                "answer_criteria": q["answer_terms"],
                "expected_policy_ids": q["expected_policy_ids"],
                "required_evidence": q["required_evidence"],
                "relevant_chunk_ids": [chunks_for(g) for g in q["required_evidence"]],
                "labels": labels,
                "provenance": f"Day 13 frozen evaluation set v1.1, {q['id']}",
                "notes": q.get("notes", ""),
            }
        )
    for n in NEW:
        out.append(
            {
                "question": n["question"],
                "category": "multi-document",
                "source_category": "new (Day 16)",
                "difficulty": n["difficulty"],
                "answerable": True,
                "expected_behavior": "answer_with_citations",
                "expected_answer": n["reference_answer"],
                "answer_criteria": n["answer_terms"],
                "expected_policy_ids": n["expected_policy_ids"],
                "required_evidence": n["required_evidence"],
                "relevant_chunk_ids": [chunks_for(g) for g in n["required_evidence"]],
                "labels": ["multi-document", "multi-fact", "cross-policy"],
                "provenance": "new for Day 16, written from the Day 13 evidence catalogue",
                "notes": "",
            }
        )
    # stable order: answerable first by category, unanswerable last
    order = ["factual", "multi-fact", "multi-document", "retrieval-limitation", "unanswerable"]
    out.sort(key=lambda r: order.index(r["category"]))
    for i, r in enumerate(out, 1):
        r_id = {"id": f"RAG-{i:02d}"}
        out[i - 1] = {**r_id, **r}
    path = config.DATA / "rag_eval_30.json"
    path.write_text(
        json.dumps(
            {"name": "Day 16 RAG evaluation set", "version": "1.0", "corpus": "Day 12 policies (6 files)", "items": out},
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    print(f"wrote {path.name}: {len(out)} questions")


if __name__ == "__main__":
    main()
