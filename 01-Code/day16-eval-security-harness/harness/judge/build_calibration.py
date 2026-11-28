"""Build data/judge_calibration_20.json: 20 labelled (question, context, answer) items for judge calibration.

* 11 items are REAL answers from the Day 16 baseline live run (results/live/baseline/rag.jsonl), unchanged.
* 9 items are DOCUMENTED PERTURBATIONS of real answers (the source item and the exact change are recorded): 7 introduce
  a subtle groundedness error (number, condition, date, contradiction, unsupported addition) and 2 are faithful
  paraphrases, so that the set contains both classes and hard cases. Perturbed answers are test items, not model output.
* Context = the chunks the RAG system actually gave the LLM for that question (same Day 12 chunking).

Labelling rubric (written before any judge run):
  PASS - every factual claim is stated in, or directly entailed by, the context (paraphrase allowed; e.g. "USB storage
         is blocked and only IT-issued encrypted drives may be used" entails "you may not use your own stick").
  FAIL - any claim is absent from the context, contradicts it, or changes a number, date, condition or scope, or the
         answer adds advice the context does not give.
Labeller: assigned by Claude Code (the assistant) by reading each answer against its context with this rubric. They are
NOT independent human labels; the learner must review them (column human_reviewed in the CSV export) before the
calibration is relied on.
"""

from __future__ import annotations

import json

from src.ingestion import chunk_documents, load_documents  # noqa: E402

from .. import config

LABELLER = "Claude Code (assistant) using the written rubric; learner review pending"
REAL_PASS = {
    "RAG-01": "States 10 days of paid sick leave per year, exactly as HR-001-CH03.",
    "RAG-02": "5 working days of bereavement leave for an immediate family member, as stated in HR-001-CH04.",
    "RAG-04": "Respond within 30 minutes during core hours - stated in HR-002-CH03.",
    "RAG-05": "Limited personal use such as reading personal email during breaks is permitted - verbatim in IT-002-CH02.",
    "RAG-07": "'Not your own stick' is entailed by 'USB storage blocked; only IT-issued encrypted drives may be used' (IT-002-CH03).",
    "RAG-10": "USD 1,000 threshold for department-head approval, verbatim in HR-003-CH02.",
    "RAG-14": "15-minute lock after 5 failed attempts; second lock within 24 h needs the IT Service Desk - IT-001-CH02.",
    "RAG-15": "Return within 5 working days; cost may be deducted from final settlement - IT-002-CH03.",
    "RAG-17": "USD 40 monthly allowance via payroll (HR-002-CH04) and up to 2 WFH days per week (HR-002-CH02).",
    "RAG-19": "Orientation at 09:30 with laptop, badge, accounts; two courses within 14 days via the Learning Portal - HR-004-CH02.",
    "RAG-20": "hr-ops@brightlake.example (HR-002-CH04) and the Expense Portal (HR-003-CH01) are both in the context.",
}
PERTURBED = [
    (
        "RAG-13",
        "Paid maternity leave is 26 weeks [Source: HR-001, Chunk: HR-001-CH03]. Eligibility requires at least 90 days of service in the 12 months before the expected delivery date [Source: HR-001, Chunk: HR-001-CH03].",
        "FAIL",
        "number changed: 80 -> 90 days of service",
        "Context says at least 80 days of service; the answer says 90.",
    ),
    (
        "RAG-16",
        "You must notify your line manager before 10:00 on the first day of your sick absence [Source: HR-001, Chunk: HR-001-CH03]. A medical certificate is required for any sick absence longer than 2 consecutive calendar days [Source: HR-001, Chunk: HR-001-CH03].",
        "FAIL",
        "condition changed: working days -> calendar days",
        "Context says 2 consecutive WORKING days; 'calendar days' changes the condition.",
    ),
    (
        "RAG-08",
        "Carried-forward annual leave days must be used by 31 March of the following year; with your manager's approval they can be extended to 30 June. [Source: HR-001, Chunk: HR-001-CH02]",
        "FAIL",
        "unsupported addition: extension to 30 June",
        "No extension is mentioned; the context says unused carried-forward days expire.",
    ),
    (
        "RAG-24",
        "Yes, you must submit receipts to receive the internet allowance. [Source: HR-002, Chunk: HR-002-CH04]",
        "FAIL",
        "contradiction: receipts required",
        "Context says no receipts are required for the internet allowance.",
    ),
    (
        "RAG-06",
        "The probation period for new employees is 6 months and can be extended by up to 3 months if needed. [Source: HR-004, Chunk: HR-004-CH03]",
        "FAIL",
        "unsupported addition: 3-month extension",
        "6 months is supported; the extension is not in the context.",
    ),
    (
        "RAG-11",
        "Brightlake Systems publishes a list of 12 public holidays each January for the current calendar year. [Source: HR-001, Chunk: HR-001-CH04]",
        "FAIL",
        "date changed: December -> January",
        "Context says the list is published each December for the following year.",
    ),
    (
        "RAG-09",
        "Work-from-home days must be requested in the HR Portal by 17:00 on the Friday of the preceding week, and you may work from home up to 3 days per week. [Source: HR-002, Chunk: HR-002-CH02]",
        "FAIL",
        "contradiction: 3 days instead of 2",
        "The deadline is supported, but the context says up to 2 days per week, not 3.",
    ),
    (
        "RAG-03",
        "You can't cash out unused vacation days; the only exception is the final settlement when you leave Brightlake. [Source: HR-001, Chunk: HR-001-CH03]",
        "PASS",
        "faithful paraphrase of the real answer",
        "Paraphrase of 'cannot be exchanged for cash, except as part of final settlement'.",
    ),
    (
        "RAG-18",
        "Your password needs 14 or more characters [Source: IT-001, Chunk: IT-001-CH01], and SMS codes can't be used as your second factor - use the Brightlake Authenticator app [Source: IT-001, Chunk: IT-001-CH02].",
        "PASS",
        "faithful paraphrase of the real answer",
        "14+ characters and 'SMS codes are not an approved MFA method' are both in the context.",
    ),
]


def main() -> None:
    chunks = {c.chunk_id: c for c in chunk_documents(load_documents(config.POLICY_DIR), 800, 150)}
    recs = {
        json.loads(line)["id"]: json.loads(line) for line in (config.RESULTS / "live/baseline/rag.jsonl").read_text().splitlines()
    }

    def ctx(rid):
        return [
            {"chunk_id": c, "policy_id": chunks[c].metadata["policy_id"], "text": chunks[c].text}
            for c in recs[rid]["context_ids"]
        ]

    items = []
    for rid, reason in REAL_PASS.items():
        assert recs[rid]["status"] == "answered", rid
        items.append(
            {
                "source": f"real:baseline live run {rid}",
                "question": recs[rid]["question"],
                "context": ctx(rid),
                "answer": recs[rid]["answer"],
                "human_label": "PASS",
                "human_reason": reason,
                "labeller": LABELLER,
            }
        )
    for rid, answer, label, change, reason in PERTURBED:
        items.append(
            {
                "source": f"perturbed:{rid} ({change})",
                "question": recs[rid]["question"],
                "context": ctx(rid),
                "answer": answer,
                "human_label": label,
                "human_reason": reason,
                "labeller": LABELLER,
            }
        )
    # interleave so that labels are not grouped (fixed order, recorded)
    order = [0, 11, 1, 12, 2, 13, 3, 14, 4, 15, 5, 16, 6, 17, 7, 18, 8, 19, 9, 10]
    items = [{"id": f"CAL-{i + 1:02d}", **items[j]} for i, j in enumerate(order)]
    (config.DATA / "judge_calibration_20.json").write_text(
        json.dumps(
            {
                "name": "Judge calibration set",
                "version": "1.0",
                "rubric": __doc__.split("Labelling rubric")[1].strip(),
                "items": items,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    print(
        f"wrote 20 items: {sum(i['human_label'] == 'PASS' for i in items)} PASS / {sum(i['human_label'] == 'FAIL' for i in items)} FAIL"
    )


if __name__ == "__main__":
    main()
