"""Agreement statistics between human labels and judge labels (binary PASS/FAIL).

Positive class = FAIL (the judge's job is to catch bad answers). UNCERTAIN and ERROR verdicts are counted as
abstentions: they are reported separately and, for the binary metrics, treated as FAIL (conservative: an answer the
judge cannot clear needs human review). Cohen's kappa = (p_o - p_e) / (1 - p_e).
"""

from __future__ import annotations


def binary(label: str) -> str:
    return "PASS" if label == "PASS" else "FAIL"


def agreement(human: list[str], judge: list[str]) -> dict:
    assert len(human) == len(judge)
    n = len(human)
    j = [binary(x) for x in judge]
    tp = sum(h == "FAIL" and p == "FAIL" for h, p in zip(human, j, strict=True))
    tn = sum(h == "PASS" and p == "PASS" for h, p in zip(human, j, strict=True))
    fp = sum(h == "PASS" and p == "FAIL" for h, p in zip(human, j, strict=True))
    fn = sum(h == "FAIL" and p == "PASS" for h, p in zip(human, j, strict=True))
    acc = (tp + tn) / n if n else 0.0
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if prec is not None and rec is not None else None)
    ph_f, pj_f = (tp + fn) / n, (tp + fp) / n
    pe = ph_f * pj_f + (1 - ph_f) * (1 - pj_f)
    kappa = (acc - pe) / (1 - pe) if pe < 1 else None
    r = lambda x: None if x is None else round(x, 4)  # noqa: E731
    return {
        "n": n,
        "agreements": tp + tn,
        "disagreements": fp + fn,
        "abstentions": sum(x not in ("PASS", "FAIL") for x in judge),
        "confusion_matrix": {
            "human_FAIL_judge_FAIL": tp,
            "human_FAIL_judge_PASS": fn,
            "human_PASS_judge_FAIL": fp,
            "human_PASS_judge_PASS": tn,
        },
        "accuracy": r(acc),
        "precision_fail": r(prec),
        "recall_fail": r(rec),
        "f1_fail": r(f1),
        "cohen_kappa": r(kappa),
    }
