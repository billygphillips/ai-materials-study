"""A fake language model for tests: no network, no key. It answers from the prompt text."""

from __future__ import annotations

import re

from agents.llm_providers import Message, ModelReply, estimate_tokens
from agents.scripted_bots import attention_choice

FAKE_LABEL = "FAKE MODEL: invented test data, not a real model's results"


class FakeProvider:
    """Replies with a short 'reasoning' and an answer in the requested format.

    `mode` picks what it answers: `first` (the first option), `attention` (follows an
    attention instruction, else the first option), `garbled` (no ANSWER line) or `prose`
    (names an option in prose only: must not be guessed)."""

    name = "fake"
    model = "fake-model-1"
    endpoint_host = "fake.invalid"

    def __init__(
        self,
        comprehension: dict[str, str] | None = None,
        mode: str = "attention",
        stop_reason: str = "end_turn",
        chars_per_token: int = 4,
    ):
        self.comprehension = comprehension or {}
        self.mode = mode
        self.stop_reason = stop_reason
        self.chars_per_token = chars_per_token  # how it counts prompt tokens
        self.max_tokens_seen: list[int] = []
        self.calls: list[tuple[str, list[Message]]] = []

    def send(
        self,
        system: str,
        messages: list[Message],
        *,
        max_tokens: int,
        temperature: float | None = None,
    ) -> ModelReply:
        self.calls.append((system, messages))
        self.max_tokens_seen.append(max_tokens)
        text = self._reply(messages[-1].content)
        size = len(system + "".join(m.content for m in messages)) // self.chars_per_token + 1
        out = min(estimate_tokens(text), max_tokens)
        return ModelReply(text, size, out, seconds=9.0, stop_reason=self.stop_reason)

    def _reply(self, prompt: str) -> str:
        if self.mode == "garbled":
            return "I cannot decide."
        if "ANSWER <question id>" in prompt:
            lines = []
            for qid, block in re.findall(r"Question (\S+): .*?\n((?:\[.*\n?)+)", prompt):
                ids = re.findall(r"\[(\w+)\]", block)
                lines.append(f"ANSWER {qid.rstrip(':')}: {self.comprehension.get(qid, ids[0])}")
            return "\n".join(lines)
        if "ANSWER: <option id>" in prompt:
            ids = re.findall(r"^\[(\w+)\] (.*)$", prompt, flags=re.MULTILINE)
            options = [{"id": i, "text": t} for i, t in ids]
            wanted = attention_choice(prompt, options) if self.mode == "attention" else None
            choice = wanted or options[0]["id"]
            if self.mode == "prose":
                return f"I would go with {choice}."
            return f"Let me think: the first looks right.\nANSWER: {choice}"
        return "No comment from me."
