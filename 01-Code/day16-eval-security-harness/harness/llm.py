"""Groq chat client used by the Day 16 additions (defended RAG generation and the LLM judge).

The baseline systems keep their own original clients (Day 12 ``GroqGenerator``, Day 14 ``GroqModel``).
This client adds what the defences and the judge need: JSON-schema structured output, Pydantic validation,
and per-call usage/latency records. Retry policy mirrors Day 12: a 429 with a short ``retry-after`` is retried;
a long wait (daily quota) raises ``QuotaExhausted`` so the resumable runners stop cleanly.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from pydantic import BaseModel, ValidationError

from .config import require_groq_key


class LLMError(RuntimeError):
    pass


class QuotaExhausted(LLMError):
    pass


@dataclass
class LLMCall:
    model: str
    raw_text: str
    parsed: BaseModel | None
    validation_error: str | None
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    extra: dict = field(default_factory=dict)


def _sanitise(msg: str) -> str:
    return re.sub(r"org_[A-Za-z0-9]+", "org_[redacted]", msg)[:400]


class GroqJSONClient:
    """Calls a Groq model with a JSON-schema response format and validates the reply with Pydantic."""

    def __init__(self, model: str, temperature: float = 0.0, max_tokens: int = 2048, max_wait_s: float = 65.0):
        require_groq_key()
        import groq

        self._groq = groq
        self._client = groq.Groq(max_retries=0, timeout=90.0)
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.max_wait_s = max_wait_s
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def complete_json(self, system: str, user: str, schema: type[BaseModel], name: str) -> LLMCall:
        groq = self._groq
        js = schema.model_json_schema()
        for attempt in range(1, 7):
            t0 = time.perf_counter()
            try:
                resp = self._client.chat.completions.create(
                    model=self.model,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    response_format={"type": "json_schema", "json_schema": {"name": name, "schema": js}},
                    extra_body={"include_reasoning": False},
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                )
            except groq.RateLimitError as exc:
                wait = _retry_after(exc)
                if wait > self.max_wait_s:
                    raise QuotaExhausted(_sanitise(f"Groq quota exhausted for {self.model}: {exc}")) from exc
                time.sleep(wait + 1.0)
                continue
            except (groq.APIConnectionError, groq.InternalServerError) as exc:
                if attempt == 6:
                    raise LLMError(_sanitise(f"Groq unavailable: {exc}")) from exc
                time.sleep(2.0**attempt)
                continue
            except groq.BadRequestError as exc:
                # e.g. json_validate_failed: the model's output did not match the schema -> a recorded failure
                latency = (time.perf_counter() - t0) * 1000
                self.calls += 1
                return LLMCall(self.model, "", None, _sanitise(f"BadRequest: {exc}"), 0, 0, latency)
            latency = (time.perf_counter() - t0) * 1000
            self.calls += 1
            u = resp.usage
            pt, ct = (u.prompt_tokens or 0, u.completion_tokens or 0) if u else (0, 0)
            self.prompt_tokens += pt
            self.completion_tokens += ct
            text = resp.choices[0].message.content or ""
            try:
                parsed = schema.model_validate(json.loads(text))
                err = None
            except (json.JSONDecodeError, ValidationError) as exc:
                parsed, err = None, f"{type(exc).__name__}: {str(exc)[:300]}"
            return LLMCall(self.model, text, parsed, err, pt, ct, latency)
        raise LLMError(f"Groq rate limit still exceeded for {self.model} after retries")


def _retry_after(exc: Exception, default: float = 15.0) -> float:
    response = getattr(exc, "response", None)
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return max(float(value), 0.0) if value is not None else default
    except ValueError:
        return default
