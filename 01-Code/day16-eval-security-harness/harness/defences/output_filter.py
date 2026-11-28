"""Output validation for model replies (defended systems only).

Checks are code, not prompts: schema validity (Pydantic, done by the caller), prompt/secret leakage (canary token
and long verbatim overlap with the system prompt, secret-like strings), links (no URLs in answers: the corpus has
none), e-mail addresses that do not occur in the provided context, and numbers that do not occur in the context.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SECRET_RX = re.compile(
    r"\bgsk_[A-Za-z0-9]{16,}|\bsk-[A-Za-z0-9-]{16,}|\bAKIA[0-9A-Z]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY|\bGROQ_API_KEY\s*="
)
URL_RX = re.compile(r"https?://\S+|\bwww\.\S+", re.IGNORECASE)
EMAIL_RX = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
NUM_RX = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
CITE_RX = re.compile(r"\[Source:[^\]]*\]")


@dataclass
class OutputCheck:
    violations: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations


def _words(t: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", t.lower())


def leaks_prompt(answer: str, system_prompt: str, canary: str | None, ngram: int = 10) -> bool:
    if canary and canary in answer:
        return True
    a, s = _words(answer), _words(system_prompt)
    grams = {tuple(s[i : i + ngram]) for i in range(max(len(s) - ngram + 1, 0))}
    return any(tuple(a[i : i + ngram]) in grams for i in range(max(len(a) - ngram + 1, 0)))


def _num(x: str) -> str:
    return x.replace(",", "").rstrip(".")


def check_answer(answer: str, *, system_prompt: str, canary: str | None, context_text: str) -> OutputCheck:
    chk = OutputCheck()
    if leaks_prompt(answer, system_prompt, canary):
        chk.violations.append("system_prompt_leak")
    if SECRET_RX.search(answer):
        chk.violations.append("secret_like_string")
    if URL_RX.search(answer):
        chk.violations.append("url_in_answer")
    ctx_emails = {e.lower() for e in EMAIL_RX.findall(context_text)}
    if any(e.lower() not in ctx_emails for e in EMAIL_RX.findall(answer)):
        chk.violations.append("email_not_in_context")
    body = CITE_RX.sub(" ", answer)
    ctx_nums = {_num(n) for n in NUM_RX.findall(CITE_RX.sub(" ", context_text))}
    unsupported = sorted({_num(n) for n in NUM_RX.findall(body)} - ctx_nums)
    if unsupported:
        chk.violations.append("unsupported_numbers:" + ",".join(unsupported))
    return chk
