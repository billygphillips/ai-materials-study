"""The Chat Completions format, over httpx.

OpenAI, OpenRouter (which routes to Gemini, Llama, Mistral and others) and local servers
(Ollama, LM Studio, vLLM) all accept it, so one client covers them. A local server needs no key.
"""

from __future__ import annotations

import httpx

from agents.llm_providers import (
    Message,
    ModelReply,
    ProviderError,
    estimate_tokens,
    post_json,
)

DEFAULT_BASE_URL = "https://api.openai.com/v1"


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(
        self,
        model: str,
        key: str | None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        endpoint_host: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self.endpoint_host = endpoint_host
        self._key = key  # private; None for a local server
        self._base = base_url
        self._client = httpx.Client(transport=transport)

    def __repr__(self) -> str:
        return f"OpenAICompatibleProvider(model={self.model!r}, host={self.endpoint_host!r})"

    def send(
        self, system: str, messages: list[Message], *, max_tokens: int, temperature: float
    ) -> ModelReply:
        # OpenAI's newer models refuse `max_tokens`; every other server still expects it.
        cap_name = (
            "max_completion_tokens" if self.endpoint_host == "api.openai.com" else "max_tokens"
        )
        body = {
            "model": self.model,
            cap_name: max_tokens,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                *({"role": m.role, "content": m.content} for m in messages),
            ],
        }
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        data, seconds = post_json(
            self._client, f"{self._base}/chat/completions", headers, body, secret=self._key
        )
        try:
            text = data["choices"][0]["message"]["content"] or ""
            usage = data.get("usage") or {}
        except (KeyError, IndexError, TypeError):
            raise ProviderError("the provider's answer had an unexpected shape") from None
        used_in, used_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
        estimated = used_in is None or used_out is None
        return ModelReply(
            text=text,
            input_tokens=used_in
            if used_in is not None
            else estimate_tokens(system + "".join(m.content for m in messages)),
            output_tokens=used_out if used_out is not None else estimate_tokens(text),
            seconds=seconds,
            estimated=estimated,
        )
