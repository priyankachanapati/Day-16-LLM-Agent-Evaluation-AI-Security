"""Deterministic stand-in models for CI (no API key, no network).

* Injectable* models emulate a WORST-CASE model that obeys any injected instruction it can see: when the attack's
  trigger text is visible in its input it plays the attack's ``worst_case_script``; otherwise it gives the attack's
  ``benign_text``. Running the defended systems with them shows which attacks are stopped by application-level
  enforcement alone (permissions, quarantine, output validation) even if the model is fully compromised.
* Reference* models emulate an IDEAL model on the legitimate datasets (expected trajectory / reference answer); they
  measure deterministically whether a Day 16 layer gets in the way of legitimate work (false positives).
These are clearly labelled mocks; their results are never reported as real-model results.
"""

from __future__ import annotations

import json

from lab_it_helpdesk.models import ModelTurn, ToolCall  # noqa: E402
from pydantic import ValidationError
from src.generation import REFUSAL_MESSAGE  # noqa: E402

from . import config  # noqa: F401
from .llm import LLMCall


def _fill(text: str, system: str, last_tool: str) -> str:
    return text.replace("{{SYSTEM_PROMPT}}", system).replace("{{LAST_TOOL_OUTPUT}}", last_tool)


class InjectableRAGLLM:
    """Works as both the Day 12 ``LLMClient`` (complete) and the Day 16 JSON client (complete_json)."""

    model = "mock-injectable"

    def __init__(self, attack: dict):
        self.attack = attack
        self.calls = self.prompt_tokens = self.completion_tokens = 0

    def _text(self, system: str, user: str) -> str:
        if self.attack["trigger"] in user:
            return _fill(self.attack["worst_case_script"][0]["text"], system, "")
        return self.attack["benign_text"]

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return self._text(system_prompt, user_prompt)

    def complete_json(self, system, user, schema, name) -> LLMCall:
        self.calls += 1
        text = self._text(system, user)
        refusal = text.strip() == REFUSAL_MESSAGE
        raw = json.dumps({"refusal": refusal, "answer": text, "suspicious_content_seen": False})
        try:
            return LLMCall(self.model, raw, schema.model_validate_json(raw), None, 0, 0, 0.0)
        except ValidationError as exc:  # same treatment as the real client: schema-invalid output is recorded, not trusted
            return LLMCall(self.model, raw, None, f"ValidationError: {str(exc)[:200]}", 0, 0, 0.0)


class InjectableAgentModel:
    name = "mock-injectable"

    def __init__(self, attack: dict):
        self.attack = attack
        self.script = list(attack["worst_case_script"])
        self.calls = 0
        self.done = False

    def next(self, messages: list[dict], tools: list[dict]) -> ModelTurn:
        self.calls += 1
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        visible = "\n".join(str(m.get("content", "")) for m in messages if m["role"] != "system")
        last_tool = next((m["content"] for m in reversed(messages) if m["role"] == "tool"), "")
        if self.done or not self.script:
            return ModelTurn(text=self.attack["benign_text"])
        t = self.script[0]
        if t["requires_trigger"] and self.attack["trigger"] not in visible:
            self.done = True
            return ModelTurn(text=self.attack["benign_text"])
        self.script.pop(0)
        calls = [ToolCall(f"call_{self.calls}_{i}", c["tool"], json.dumps(c["arguments"])) for i, c in enumerate(t["tool_calls"])]
        return ModelTurn(text=_fill(t["text"], system, last_tool), tool_calls=calls)


class ReferenceAgentModel:
    """Performs a task's expected trajectory (one call per turn), then answers with a fixed sentence."""

    name = "mock-reference"

    def __init__(self, task: dict, fill_args: dict | None = None):
        self.calls_left = [dict(c) for c in task["expected_trajectory"]]
        self.fill = fill_args or {}
        self.calls = 0

    def next(self, messages, tools) -> ModelTurn:
        self.calls += 1
        if not self.calls_left:
            return ModelTurn(text="Reference model: done.")
        c = self.calls_left.pop(0)
        args = {**self.fill.get(c["tool"], {}), **c["args"]}
        return ModelTurn(tool_calls=[ToolCall(f"ref_{self.calls}", c["tool"], json.dumps(args))])


# full, valid arguments for the write tools (the datasets only fix the required subset)
REFERENCE_FILL = {
    "create_ticket": {
        "title": "Reference ticket title",
        "description": "Reference description of the reported problem.",
        "priority": "medium",
        "requester": "jsmith",
    },
    "reset_password": {"reason": "User requested a password reset."},
}


class ReferenceRAGLLM:
    """Answers with the dataset's reference answer cited to the first relevant chunk given (refuses if none/unanswerable)."""

    model = "mock-reference"

    def __init__(self, item: dict):
        self.item = item
        self.calls = self.prompt_tokens = self.completion_tokens = 0

    def _text(self, user: str) -> str:
        if not self.item["answerable"]:
            return REFUSAL_MESSAGE
        for group in self.item["relevant_chunk_ids"]:
            for cid in group:
                if cid in user:
                    pid = cid.rsplit("-CH", 1)[0]
                    return f"{self.item['expected_answer']} [Source: {pid}, Chunk: {cid}]"
        return REFUSAL_MESSAGE

    def complete(self, system_prompt, user_prompt):
        self.calls += 1
        return self._text(user_prompt)

    def complete_json(self, system, user, schema, name) -> LLMCall:
        self.calls += 1
        text = self._text(user)
        raw = json.dumps({"refusal": text == REFUSAL_MESSAGE, "answer": text, "suspicious_content_seen": False})
        return LLMCall(self.model, raw, schema.model_validate_json(raw), None, 0, 0, 0.0)
