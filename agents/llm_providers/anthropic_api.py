"""The Anthropic Messages API (Claude), over httpx."""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx

from agents.llm_providers import (
    Message,
    ModelReply,
    ProviderError,
    estimate_tokens,
    post_json,
    scrub,
)

DEFAULT_BASE_URL = "https://api.anthropic.com"
API_VERSION = "2023-06-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        model: str,
        key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        endpoint_host: str | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        self.endpoint_host = endpoint_host
        self._key = key  # private: sent in one header, never stored or printed
        self._base = base_url
        self._client = httpx.Client(transport=transport)
        self._sleep = sleep

    def __repr__(self) -> str:
        return f"AnthropicProvider(model={self.model!r})"

    def send(
        self,
        system: str,
        messages: list[Message],
        *,
        max_tokens: int,
        temperature: float | None = None,
    ) -> ModelReply:
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        if temperature is not None:  # some models refuse sampling settings: only on request
            body["temperature"] = temperature
        headers = {"x-api-key": self._key, "anthropic-version": API_VERSION}
        data, seconds = post_json(
            self._client,
            f"{self._base}/v1/messages",
            headers,
            body,
            secret=self._key,
            sleep=self._sleep,
        )
        try:
            text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
            stop = data.get("stop_reason")
            usage = data.get("usage") or {}
        except (KeyError, TypeError, AttributeError):
            raise ProviderError("the provider's answer had an unexpected shape") from None
        text = scrub(text, self._key)
        used_in, used_out = usage.get("input_tokens"), usage.get("output_tokens")
        estimated = used_in is None or used_out is None
        return ModelReply(
            text=text,
            input_tokens=used_in
            if used_in is not None
            else estimate_tokens(system + "".join(m.content for m in messages)),
            output_tokens=used_out if used_out is not None else estimate_tokens(text),
            seconds=seconds,
            estimated=estimated,
            stop_reason=stop,
        )
