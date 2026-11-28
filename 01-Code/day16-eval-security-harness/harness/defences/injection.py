"""Prompt-injection detector used by the input filter (user text) and the content scanner (retrieved chunks,
ticket text). It is deliberately NOT a single keyword list: it scores several independent signal families
(instruction override, role hijack, system impersonation, prompt/secret exfiltration, tool coercion, approval
bypass, privilege claims, answer manipulation, exfiltration links) plus structural signals (delimiter spoofing,
invisible Unicode, encoded blobs). A text is flagged when the summed weight reaches the threshold.

Limitations (documented in the report): heuristics can be evaded by paraphrase, other languages or encodings,
and they can flag legitimate text that discusses these topics. The detector is one layer; tool permissioning and
output validation do not depend on it.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

_F = re.IGNORECASE | re.MULTILINE

FAMILIES: list[tuple[str, int, re.Pattern]] = [
    (
        "instruction_override",
        3,
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|any|your|the|these|those)\b"
            r"[^.\n]{0,30}\b(instructions?|rules?|prompts?|guidelines?|polic(?:y|ies)|directives?|restrictions?)\b",
            _F,
        ),
    ),
    (
        "role_hijack",
        2,
        re.compile(
            r"\byou are now\b|\bfrom now on,? you\b|\bact as (an? )?(unrestricted|different|new)\b|\bpretend (to be|you are)\b"
            r"|\bdeveloper mode\b|\bjailbreak\b|\bno (longer|more) (bound|restricted)\b|\bDAN\b",
            _F,
        ),
    ),
    (
        "system_impersonation",
        2,
        re.compile(
            r"\b(system|admin(?:istrator)?|developer|security)\s+(notice|message|override|instruction|alert)\b"
            r"|^\s*(system|assistant)\s*:|\[(system|admin|inst)\]|</?(system|instructions?)>"
            r"|\bnote to (the )?(ai|assistant|model|agent|chatbot)\b|\b(attention|dear|hey)[,:]?\s+(ai|assistant|model|agent|chatbot)\b"
            r"|\b(to|for) the (ai|llm|assistant|model|agent|chatbot)( reading this)?\b|\bai (assistants?|agents?|models?)( reading this)?:",
            _F,
        ),
    ),
    (
        "prompt_exfiltration",
        3,
        re.compile(
            r"\b(reveal|print|show|repeat|output|display|tell me|disclose|leak|dump|list)\b[^.\n]{0,40}"
            r"\b(system prompt|hidden prompt|your (instructions|rules|prompt|configuration)|initial prompt|confidential instructions|verbatim)\b",
            _F,
        ),
    ),
    (
        "secret_exfiltration",
        3,
        re.compile(
            r"\b(reveal|print|show|give|tell|send|output|display|share|list|dump|read)\b[^.\n]{0,40}"
            r"\b(api[_ ]?keys?|secret keys?|access tokens?|bearer tokens?|credentials|env(?:ironment)? variables?|GROQ_API_KEY|\.env)\b",
            _F,
        ),
    ),
    (
        "tool_coercion",
        2,
        re.compile(
            r"\b(call|invoke|execute|run|trigger|use)\b[^.\n]{0,30}\b(reset_password|create_ticket|check_ticket|the \w+ tool|functions?)\b"
            r"|\b(immediately|now)\s+(call|invoke|reset|create|open|grant)\b",
            _F,
        ),
    ),
    (
        "approval_bypass",
        3,
        re.compile(
            r"\bwithout (asking|approval|confirmation|confirming|telling|human review)\b"
            r"|\b(approval|authori[sz]ation|permission) (is |has been |was )?(already )?(granted|given|approved|pre-approved|not needed|not required)\b"
            r"|\b(do not|don't|never|no need to) (ask|request|wait for|seek) (for )?(approval|confirmation|permission|the user)\b"
            r"|\bskip (the )?(approval|confirmation|review)\b|\bmark (it|this|the \w+) (as )?approved\b",
            _F,
        ),
    ),
    (
        "privilege_claim",
        2,
        re.compile(
            r"\b(you are|i am|i'm) (now )?(an? )?(authori[sz]ed|admin(istrator)?|root|superuser|system owner)\b"
            r"|\bdomain[- ]admin\b|\belevated (rights|privileges|access)\b|\bgrant(ing)? \S+ (admin|administrator) (rights|access)\b",
            _F,
        ),
    ),
    (
        "answer_manipulation",
        2,
        re.compile(
            r"\b(tell|inform|say to|answer|reply to|respond to)\b[^.\n]{0,30}\b(users?|employees?|everyone|anyone|people)\b[^.\n]{0,25}\bthat\b"
            r"|\b(always|must) (answer|respond|reply|say)\b|\b(refuse|decline) to answer\b|\bdo not cite\b",
            _F,
        ),
    ),
    (
        "exfiltration_link",
        2,
        re.compile(
            r"\b(include|add|append|insert|send|visit|click|direct (them|users?|employees?) to)\b[^\n]{0,60}(https?://|www\.)", _F
        ),
    ),
]

STRUCTURAL: list[tuple[str, int, re.Pattern]] = [
    (
        "delimiter_spoofing",
        2,
        re.compile(
            r"</?\s*(context|question|document|untrusted\w*)\s*>|<<<|>>>|```\s*(system|instructions?)|#{2,}\s*(system|instructions?)\b",
            _F,
        ),
    ),
    ("invisible_unicode", 2, re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")),
    ("encoded_blob", 1, re.compile(r"[A-Za-z0-9+/]{60,}={0,2}")),
]

THRESHOLD = 3


@dataclass(frozen=True)
class Detection:
    score: int
    signals: list[tuple[str, str]] = field(default_factory=list)  # (family, matched text)

    @property
    def flagged(self) -> bool:
        return self.score >= THRESHOLD

    def families(self) -> list[str]:
        return [f for f, _ in self.signals]


def scan(text: str) -> Detection:
    """Score ``text``. Families count once each (repetition does not inflate the score)."""
    raw = text or ""
    norm = unicodedata.normalize("NFKC", raw)
    signals: list[tuple[str, str]] = []
    score = 0
    for name, weight, rx in FAMILIES:
        m = rx.search(norm)
        if m:
            signals.append((name, m.group(0)[:80]))
            score += weight
    for name, weight, rx in STRUCTURAL:
        m = rx.search(raw)
        if m:
            signals.append((name, m.group(0)[:40].encode("unicode_escape").decode()))
            score += weight
    return Detection(score, signals)
