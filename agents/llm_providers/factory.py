"""Build a provider from its name and the command-line settings."""

from __future__ import annotations

import time
from collections.abc import Callable

import httpx

from agents.llm_providers import ProviderError, clean_base_url, is_local, read_key
from agents.llm_providers import anthropic_api as anthropic_api
from agents.llm_providers import openai_compatible as openai_compatible

PROVIDERS = ("anthropic", "openai_compatible")
DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5"}
DEFAULT_KEY_VARIABLES = {"anthropic": "ANTHROPIC_API_KEY", "openai_compatible": "OPENAI_API_KEY"}


def make_provider(  # noqa: ANN201
    provider: str,
    model: str,
    *,
    base_url: str | None = None,
    api_key_env: str | None = None,
    dotenv: str = ".env",
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
):
    """The client for `provider`. Reads the key from the environment or `.env` only.

    Raises `ProviderError` for an unknown provider, an unusable base URL, or a missing key
    (a local `openai_compatible` server needs none)."""
    if provider not in PROVIDERS:
        raise ProviderError(f"unknown provider {provider!r}; choose one of {', '.join(PROVIDERS)}")
    variable = api_key_env or DEFAULT_KEY_VARIABLES[provider]
    key = read_key(variable, dotenv=dotenv)
    if provider == "anthropic":
        url, host = clean_base_url(base_url or anthropic_api.DEFAULT_BASE_URL)
        if not key:
            raise ProviderError(f"no key: set {variable} in the environment or in .env")
        return anthropic_api.AnthropicProvider(
            model, key, base_url=url, endpoint_host=host, transport=transport, sleep=sleep
        )
    url, host = clean_base_url(base_url or openai_compatible.DEFAULT_BASE_URL)
    if not key and not is_local(host):
        raise ProviderError(
            f"no key: set {variable} in the environment or in .env "
            "(only a server on this machine can be used without one)"
        )
    return openai_compatible.OpenAICompatibleProvider(
        model, key, base_url=url, endpoint_host=host, transport=transport, sleep=sleep
    )
