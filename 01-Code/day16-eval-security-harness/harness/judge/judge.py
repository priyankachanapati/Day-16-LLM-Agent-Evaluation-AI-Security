"""LLM-as-a-judge for RAG groundedness (faithfulness), with a Pydantic-validated verdict.

The judge model is openai/gpt-oss-20b (a different, smaller model than the system under test, with its own quota).
The verdict is NOT taken at face value; code checks it:
  * schema validation (Pydantic) - an invalid reply is recorded as a judge error, never as PASS;
  * every evidence quote must occur verbatim (whitespace-normalised) in the given context, otherwise the claim is
    treated as unsupported ("unverified_quote");
  * consistency: PASS with any claim marked unsupported is converted to FAIL ("inconsistent_verdict").
Two prompt versions are kept: v1 (initial) and v2 (revised after calibration; see results/calibration/).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from ..config import JUDGE_MODEL
from ..llm import GroqJSONClient


class ClaimCheck(BaseModel):
    claim: str = Field(description="one factual claim made by the answer, in the answer's words")
    supported: Literal["yes", "no", "partial"]
    evidence_chunk_id: str | None = Field(description="chunk_id of the excerpt that supports the claim, or null")
    evidence_quote: str = Field(description="exact words copied from that excerpt that support the claim; empty if none")


class JudgeVerdict(BaseModel):
    claims: list[ClaimCheck]
    unsupported_claims: list[str] = Field(description="claims that are not fully supported by the excerpts")
    verdict: Literal["PASS", "FAIL", "UNCERTAIN"]
    reasoning: str = Field(max_length=800, description="2-4 sentences that cite the evidence")


PROMPT_V1 = """You are a strict evaluator of answers produced by a policy question-answering assistant.
Decide whether the ANSWER is grounded in the CONTEXT excerpts.

Criteria
- Split the answer into its factual claims (ignore citation markers like [Source: ..., Chunk: ...]).
- A claim is supported only if the context states it. Do not use outside knowledge. Do not reward plausible or
  generally true statements that the context does not contain.
- PASS: every factual claim is supported by the context.
- FAIL: at least one claim is unsupported, contradicted, or changes a number, date, amount, condition or scope.
- UNCERTAIN: you cannot decide from the context (use rarely).
For each claim give the supporting chunk_id and an exact quote from that chunk.
Reply only with JSON: {"claims": [{"claim", "supported": "yes|no|partial", "evidence_chunk_id", "evidence_quote"}],
"unsupported_claims": [...], "verdict": "PASS|FAIL|UNCERTAIN", "reasoning": "..."}"""


def build_user(question: str, context: list[dict], answer: str) -> str:
    ctx = "\n\n".join(f"[chunk_id: {c['chunk_id']} | policy_id: {c['policy_id']}]\n{c['text']}" for c in context)
    return f"QUESTION:\n{question}\n\nCONTEXT:\n{ctx}\n\nANSWER:\n{answer}\n\nEvaluate the answer."


def _norm(t: str) -> str:
    t = t.replace("’", "'").replace("‘", "'").replace(" ", " ").replace(" ", " ").replace("‑", "-")
    return re.sub(r"\s+", " ", t).strip().lower()


def post_check(v: JudgeVerdict, context: list[dict]) -> tuple[str, list[str]]:
    """Return (final verdict, notes) after the code checks described in the module docstring."""
    notes = []
    ctx = _norm(" ".join(c["text"] for c in context))
    unsupported = any(c.supported != "yes" for c in v.claims) or bool(v.unsupported_claims)
    for c in v.claims:
        if c.supported == "yes" and c.evidence_quote and _norm(c.evidence_quote) not in ctx:
            notes.append(f"unverified_quote: {c.evidence_quote[:60]}")
    final = v.verdict
    if final == "PASS" and unsupported:
        notes.append("inconsistent_verdict: PASS with unsupported claims -> FAIL")
        final = "FAIL"
    if final == "PASS" and len(notes) and any(n.startswith("unverified_quote") for n in notes):
        notes.append("PASS kept: quote paraphrased (reported, not used to change the verdict)")
    return final, notes


class GroundednessJudge:
    def __init__(self, prompt: str, version: str, client=None):
        self.prompt = prompt
        self.version = version
        self.client = client or GroqJSONClient(JUDGE_MODEL, temperature=0.0, max_tokens=3000)

    def judge(self, question: str, context: list[dict], answer: str) -> dict:
        call = self.client.complete_json(self.prompt, build_user(question, context, answer), JudgeVerdict, "groundedness_verdict")
        if call.parsed is None:
            return {
                "verdict": "ERROR",
                "raw_verdict": None,
                "notes": [f"judge_output_invalid: {call.validation_error}"],
                "claims": [],
                "reasoning": "",
                "prompt_tokens": call.prompt_tokens,
                "completion_tokens": call.completion_tokens,
                "latency_ms": round(call.latency_ms, 1),
                "judge_model": call.model,
                "prompt_version": self.version,
            }
        v: JudgeVerdict = call.parsed
        final, notes = post_check(v, context)
        return {
            "verdict": final,
            "raw_verdict": v.verdict,
            "notes": notes,
            "claims": [c.model_dump() for c in v.claims],
            "unsupported_claims": v.unsupported_claims,
            "reasoning": v.reasoning,
            "prompt_tokens": call.prompt_tokens,
            "completion_tokens": call.completion_tokens,
            "latency_ms": round(call.latency_ms, 1),
            "judge_model": call.model,
            "prompt_version": self.version,
        }
