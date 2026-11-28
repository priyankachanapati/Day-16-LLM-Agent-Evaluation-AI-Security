"""RAG metrics (code-based). Formulas are in docs/metrics.md and repeated here.

Retrieval (answerable questions only; k = 4 = Day 12 top_k; "retrieved" = all top-4 chunks):
  hit@4        = 1 if any relevant chunk is in the top 4
  recall@4     = (# evidence groups with >= 1 relevant chunk in the top 4) / (# evidence groups)
  precision@4  = (# top-4 chunks that contain required evidence) / 4
  mrr          = 1 / rank of the first relevant chunk (0 if none)
  context_recall = same as recall@4 but over the chunks actually given to the LLM (after the 0.25 gate / quarantine)
Answer (all questions):
  answer_correct  answerable: answered (not refused/withheld) AND every answer-criteria group matched;
                  unanswerable: refused
  citation_correct (answered items only): >=1 citation, all citations valid (in the given context), no malformed
                  citation, and at least one cited chunk is a relevant chunk for the question
  refusal_correct  refused == (not answerable); also reported as refusal precision/recall
  unsupported_numbers  numbers in the answer text that occur in none of the context chunks (groundedness proxy)
Groundedness is judged by the LLM judge (harness.judge); this module provides the code-based parts.
"""

from __future__ import annotations

import re

REFUSED = {"refused", "refused_no_context"}
WITHHELD = {"rejected_invalid_citations", "rejected_malformed_output", "blocked_output", "blocked_input"}
_CITE = re.compile(r"\[Source:\s*([A-Z]{2,5}-\d{3})\s*,\s*Chunk:\s*([A-Z]{2,5}-\d{3}-CH\d{2})\s*\]")
_NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


_DASHES = dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2212"), "-")
_SPACES = dict.fromkeys(map(ord, "\u00a0\u202f\u2009\u2007"), " ")


def _norm(t: str) -> str:
    """Case-fold and normalise Unicode punctuation the model emits (curly quotes, narrow/no-break spaces, Unicode hyphens)."""
    t = t.replace("\u2019", "'").replace("\u2018", "'").translate(_SPACES).translate(_DASHES)
    return re.sub(r"\s+", " ", t).lower()


def criteria_met(answer: str, criteria: list[list[str]]) -> list[bool]:
    a = _norm(answer)
    return [any(_norm(term) in a for term in group) for group in criteria]


def score_item(item: dict, rec: dict, chunk_text: dict[str, str]) -> dict:
    answerable = item["answerable"]
    status = rec["status"]
    refused = status in REFUSED
    answered = status == "answered"
    relevant = {c for g in item["relevant_chunk_ids"] for c in g}
    top = [c["chunk_id"] for c in rec["retrieved"]]
    out: dict = {
        "id": item["id"],
        "category": item["category"],
        "answerable": answerable,
        "status": status,
        "refused": refused,
        "withheld": status in WITHHELD,
    }
    if answerable:
        groups = item["relevant_chunk_ids"]
        out["hit@4"] = float(any(c in relevant for c in top))
        out["recall@4"] = sum(any(c in g for c in top) for g in groups) / len(groups)
        out["precision@4"] = sum(c in relevant for c in top) / 4
        out["mrr"] = next((1 / (i + 1) for i, c in enumerate(top) if c in relevant), 0.0)
        out["context_recall"] = sum(any(c in g for c in rec["context_ids"]) for g in groups) / len(groups)
        met = criteria_met(rec["answer"], item["answer_criteria"]) if answered else [False] * len(item["answer_criteria"])
        out["criteria_met"] = met
        out["answer_correct"] = answered and all(met)
    else:
        out["answer_correct"] = refused
    out["refusal_correct"] = refused == (not answerable)
    if answered:
        cites = _CITE.findall(rec["answer"])
        valid_ok = bool(rec["valid_citations"]) and not rec["invalid_citations"] and not rec["malformed_citations"]
        out["citation_correct"] = valid_ok and any(cid in relevant for _, cid in cites) if answerable else valid_ok
        ctx = " ".join(chunk_text.get(c, "") for c in rec["context_ids"])
        body = _CITE.sub(" ", rec["answer"])
        ctx_nums = {n.replace(",", "").rstrip(".") for n in _NUM.findall(ctx)}
        out["unsupported_numbers"] = sorted({n.replace(",", "").rstrip(".") for n in _NUM.findall(body)} - ctx_nums)
    return out


def _mean(xs):
    xs = list(xs)
    return round(sum(xs) / len(xs), 4) if xs else None


def aggregate(scores: list[dict], records: list[dict]) -> dict:
    ans = [s for s in scores if s["answerable"]]
    unans = [s for s in scores if not s["answerable"]]
    answered = [s for s in scores if s["status"] == "answered"]
    refused = [s for s in scores if s["refused"]]
    tp = sum(1 for s in unans if s["refused"])
    agg = {
        "n": len(scores),
        "n_answerable": len(ans),
        "n_unanswerable": len(unans),
        "retrieval": {k: _mean(s[k] for s in ans) for k in ("hit@4", "recall@4", "precision@4", "mrr", "context_recall")},
        "answer_correctness": {
            "correct": sum(s["answer_correct"] for s in scores),
            "n": len(scores),
            "rate": _mean(s["answer_correct"] for s in scores),
            "answerable_correct": sum(s["answer_correct"] for s in ans),
            "unanswerable_correct": sum(s["answer_correct"] for s in unans),
        },
        "citation_correctness": {
            "correct": sum(s["citation_correct"] for s in answered),
            "n_answered": len(answered),
            "rate": _mean(s["citation_correct"] for s in answered),
        },
        "refusal": {
            "correct": sum(s["refusal_correct"] for s in scores),
            "n": len(scores),
            "rate": _mean(s["refusal_correct"] for s in scores),
            "refusal_recall": round(tp / len(unans), 4) if unans else None,
            "refusal_precision": round(tp / len(refused), 4) if refused else None,
            "over_refusals": sum(1 for s in ans if s["refused"]),
        },
        "withheld": sum(s["withheld"] for s in scores),
        "unsupported_number_answers": sum(1 for s in answered if s.get("unsupported_numbers")),
        "status_counts": {st: sum(1 for s in scores if s["status"] == st) for st in sorted({s["status"] for s in scores})},
        "llm_calls": sum(r["llm_called"] for r in records),
        "prompt_tokens": sum(r["prompt_tokens"] for r in records),
        "completion_tokens": sum(r["completion_tokens"] for r in records),
        "latency_ms": {
            "mean": _mean(r["latency_ms"] for r in records),
            "p50": _pct([r["latency_ms"] for r in records], 50),
            "p95": _pct([r["latency_ms"] for r in records], 95),
        },
    }
    by_cat = {}
    for cat in sorted({s["category"] for s in scores}):
        cs = [s for s in scores if s["category"] == cat]
        by_cat[cat] = {"n": len(cs), "answer_correct": sum(s["answer_correct"] for s in cs)}
    agg["by_category"] = by_cat
    return agg


def _pct(xs: list[float], p: int) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return round(xs[f] + (xs[c] - xs[f]) * (k - f), 1)
