"""Clients for language-model providers, built on httpx (no provider SDK).

A provider has one method, `send(system, messages, ...)`, that returns the model's text and
the token counts. Two are built: `anthropic` (the Claude Messages API) and `openai_compatible`
(the Chat Completions format, which OpenAI, OpenRouter and local servers such as Ollama,
LM Studio and vLLM all speak). A test passes an `httpx.MockTransport`, so nothing in the tests
or in CI touches the network.

Keys. A key is read by `read_key` from the environment or a `.env` file, handed to the client
once, and kept in a private attribute that `repr` hides. It is sent only in a request header.
Every error message goes through `redact`, so a key cannot reach a log or a report even if a
server echoes it back. Nothing in this package stores a key.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
TIMEOUT_SECONDS = 120.0
ERROR_BODY_CHARS = 300  # how much of an error body is shown (after redaction)


class ProviderError(RuntimeError):
    """A provider call failed, or the settings are unusable. The message never has a key."""


@dataclass(frozen=True)
class Message:
    role: str  # "user" or "assistant"
    content: str


@dataclass(frozen=True)
class ModelReply:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float = 0.0  # how long the call took
    estimated: bool = False  # True when the server gave no token counts and we counted


class Provider(Protocol):
    """What the runner needs from a model client."""

    name: str
    model: str
    endpoint_host: str | None

    def send(
        self, system: str, messages: list[Message], *, max_tokens: int, temperature: float
    ) -> ModelReply: ...


def redact(text: str, *secrets: str | None) -> str:
    """`text` with every non-empty secret replaced."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[key removed]")
    return text


def estimate_tokens(text: str) -> int:
    """A rough count (about four characters a token) for servers that report none."""
    return max(1, len(text) // 4)


# Keys ----------------------------------------------------------------------------------


def _dotenv_value(path: Path, name: str) -> str | None:
    """`NAME=value` from a `.env` file (plain lines; quotes around the value are removed)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.removeprefix("export ").strip()
        if key == name:
            return value.strip().strip("'\"") or None
    return None


def read_key(name: str, *, dotenv: Path | str = ".env") -> str | None:
    """The key stored under the variable `name`: environment first, then the `.env` file."""
    return os.environ.get(name) or _dotenv_value(Path(dotenv), name)


# Base URLs -----------------------------------------------------------------------------


def clean_base_url(url: str) -> tuple[str, str]:
    """(url without a trailing slash, host[:port]). Refuses anything that could carry a secret.

    A user name or password, a query string or a fragment in the base URL is refused (a key
    pasted into one would end up in provenance or a log); the message does not repeat it."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ProviderError("the base URL must start with http:// or https:// and name a host")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ProviderError(
            "the base URL must not contain a user name, password, query string or fragment; "
            "give keys through the environment"
        )
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    return url.strip().rstrip("/"), host


def is_local(host: str) -> bool:
    return host.rsplit(":", 1)[0].strip("[]") in LOCAL_HOSTS or host in LOCAL_HOSTS


# Shared HTTP ------------------------------------------------------------------------------


def post_json(
    client: httpx.Client, url: str, headers: dict[str, str], body: dict, *, secret: str | None
) -> tuple[dict, float]:
    """POST and parse; raises `ProviderError` (redacted) on any failure. Returns the JSON
    and the seconds the call took."""
    started = time.monotonic()
    try:
        response = client.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
    except httpx.HTTPError as exc:
        raise ProviderError(redact(f"the request failed: {type(exc).__name__}", secret)) from None
    seconds = time.monotonic() - started
    if response.status_code >= 300:
        snippet = redact(response.text[:ERROR_BODY_CHARS], secret)
        raise ProviderError(f"the provider answered HTTP {response.status_code}: {snippet}")
    try:
        return response.json(), seconds
    except ValueError:
        raise ProviderError("the provider's answer was not JSON") from None


from agents.llm_providers.factory import make_provider  # noqa: E402

__all__ = [
    "Message",
    "ModelReply",
    "Provider",
    "ProviderError",
    "make_provider",
    "read_key",
    "redact",
]
