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

import contextlib
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

import httpx

LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
TIMEOUT_SECONDS = 120.0
ERROR_BODY_CHARS = 300  # how much of an error body is shown (after redaction)


class ProviderError(RuntimeError):
    """A provider call failed, or the settings are unusable. The message never has a key.

    `retryable` is True for a failure that may pass (rate limit, overload, server error,
    timeout, dropped connection); the client retries those a few times before giving up."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class Message:
    role: str  # "user" or "assistant"
    content: str


@dataclass(frozen=True)
class ModelReply:
    text: str
    input_tokens: int
    output_tokens: int
    seconds: float = 0.0  # how long the call took (including retries)
    estimated: bool = False  # True when the server gave no token counts and we counted
    stop_reason: str | None = None  # why the model stopped (end_turn, max_tokens, stop, length)


class Provider(Protocol):
    """What the runner needs from a model client."""

    name: str
    model: str
    endpoint_host: str | None

    def send(
        self,
        system: str,
        messages: list[Message],
        *,
        max_tokens: int,
        temperature: float | None = None,
    ) -> ModelReply: ...


_KEY_LIKE = re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}")
_SECRET_NAME = re.compile(r"(api_?key|token|secret|password)", re.IGNORECASE)


def redact(text: str, *secrets: str | None) -> str:
    """`text` with every non-empty secret replaced."""
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[key removed]")
    return text


def scrub(text: str, *secrets: str | None) -> str:
    """`text` with the given secrets, every secret-looking value in the environment (names
    containing key, token, secret or password) and anything shaped like an `sk-...` key
    replaced. Run on the WHOLE text, before any cutting, so a key cannot survive in pieces.
    It can over-redact (an `sk-` word that is not a key, or a short value in a variable whose
    name mentions a token); losing a harmless word is the safe side of the trade."""
    env = [v for k, v in os.environ.items() if _SECRET_NAME.search(k) and len(v) >= 8]
    # Longest first, so a secret that contains another is removed whole.
    for secret in sorted({*(s for s in secrets if s), *env}, key=len, reverse=True):
        text = text.replace(secret, "[key removed]")
    return _KEY_LIKE.sub("[key removed]", text)


def estimate_tokens(text: str) -> int:
    """A rough count (about four characters a token) for servers that report none."""
    return max(1, len(text) // 4)


def pessimistic_tokens(text: str) -> int:
    """A deliberately high count (two characters a token) for the budget check: real
    tokenizers rarely do worse on English, and the runner scales it by what earlier calls
    showed."""
    return len(text) // 2 + 1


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


def is_local(host: str) -> bool:
    return host.rsplit(":", 1)[0].strip("[]") in LOCAL_HOSTS or host in LOCAL_HOSTS


def clean_base_url(url: str) -> tuple[str, str]:
    """(url without a trailing slash, host[:port]). Refuses anything that could carry a secret.

    A user name or password, a query string or a fragment in the base URL is refused (a key
    pasted into one would end up in provenance or a log; the message does not repeat it). So
    is plain `http://` for an address that is not on this machine: a key would travel
    unencrypted."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ProviderError("the base URL must start with http:// or https:// and name a host")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ProviderError(
            "the base URL must not contain a user name, password, query string or fragment; "
            "give keys through the environment"
        )
    host = parts.hostname + (f":{parts.port}" if parts.port else "")
    if parts.scheme == "http" and not is_local(host):
        raise ProviderError("a plain http:// address is only allowed on this machine; use https://")
    return url.strip().rstrip("/"), host


# Shared HTTP ------------------------------------------------------------------------------


RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})
MAX_RETRIES = 3
BACKOFF_SECONDS = 2.0  # doubled each retry: 2, 4, 8
BACKOFF_CAP_SECONDS = 30.0


def post_json(
    client: httpx.Client,
    url: str,
    headers: dict[str, str],
    body: dict,
    *,
    secret: str | None,
    sleep: Callable[[float], None] = time.sleep,
    max_retries: int = MAX_RETRIES,
) -> tuple[dict, float]:
    """POST and parse; raises `ProviderError` (redacted) on any failure. Returns the JSON
    and the seconds the calls took.

    A retryable failure (429, 5xx including 529 overloaded, timeout, dropped connection) is
    tried again up to `max_retries` times with a doubling pause; a provider-sent
    `retry-after` shorter than the cap is respected. Anything else fails at once. Tokens are
    only spent by a call that succeeded, so retries add no tokens to the count."""
    started = time.monotonic()
    attempt = 0
    while True:
        error: ProviderError
        try:
            response = client.post(url, headers=headers, json=body, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            error = ProviderError(
                scrub(f"the request failed: {type(exc).__name__}", secret), retryable=True
            )
            response = None
        if response is not None:
            if response.status_code < 300:
                try:
                    return response.json(), time.monotonic() - started
                except ValueError:
                    raise ProviderError("the provider's answer was not JSON") from None
            # Redact the whole body first, then cut: a key must not straddle the cut.
            snippet = scrub(response.text, secret)[:ERROR_BODY_CHARS]
            error = ProviderError(
                f"the provider answered HTTP {response.status_code}: {snippet}",
                retryable=response.status_code in RETRYABLE_STATUS,
            )
        if not error.retryable or attempt >= max_retries:
            raise error
        pause = min(BACKOFF_SECONDS * 2**attempt, BACKOFF_CAP_SECONDS)
        if response is not None:
            with contextlib.suppress(ValueError):
                asked = float(response.headers.get("retry-after", 0))
                pause = min(max(pause, asked), BACKOFF_CAP_SECONDS)
        sleep(pause)
        attempt += 1


from agents.llm_providers.factory import make_provider  # noqa: E402

__all__ = [
    "Message",
    "ModelReply",
    "Provider",
    "ProviderError",
    "make_provider",
    "read_key",
    "redact",
    "scrub",
]
