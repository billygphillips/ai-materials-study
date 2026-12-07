"""The completion code and the redirect target, worked out when a session is complete.

A per-session code is derived, not stored: HMAC-SHA256 over the session id, keyed with the
server's `COMPLETION_SECRET` and the session's `token_hash` (a secret that only the database
holds, different for every session). So:

- it is the same every time the participant reloads or resumes the session;
- it cannot be guessed from another session's code, nor worked out from a participant id;
- it cannot be worked out from a copy of the database alone, because the server secret is
  not in the database (a demo copy without the secret uses an empty one: demo codes are not
  protected);
- nothing new is stored, and a researcher can list every code with `cli completion-codes`
  (it needs the same secret).

The participant cannot work out their own code either: the message is the session id, which
is never sent to the browser. If the study sets `study_code`, every completing participant
gets that one code instead (a platform's single study-wide code).
"""

from __future__ import annotations

import base64
import hmac
from hashlib import sha256
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, Field

from api.models import StudySession
from engine.config import Completion as CompletionConfig
from engine.config import check_redirect_url

CODE_CHARS = 10  # 50 bits, in two groups of five


class CompletionInfo(BaseModel):
    """What the client shows or follows when the session is complete."""

    mode: str = Field(description='"code" (show the code) or "redirect" (send them on).')
    code: str = Field(description="The session's completion code.")
    redirect_url: str | None = Field(
        default=None, description="Redirect mode only: the configured URL with `code=` added."
    )


def completion_code(row: StudySession, prefix: str | None, secret: str = "") -> str:
    key = f"{secret}|{row.token_hash}".encode()
    digest = hmac.new(key, f"completion:{row.id}".encode(), sha256).digest()
    text = base64.b32encode(digest).decode("ascii")[:CODE_CHARS]
    code = f"{text[:5]}-{text[5:]}"
    return f"{prefix}-{code}" if prefix else code


def add_code(url: str, code: str) -> str:
    """The URL with `code=<code>` added to its query (replacing a `code` already there)."""
    parts = urlsplit(check_redirect_url(url))
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "code"]
    query.append(("code", code))
    return urlunsplit(parts._replace(query=urlencode(query)))


def session_code(row: StudySession, config: CompletionConfig, secret: str = "") -> str:
    """The code this session gets when complete: the study-wide one if set, else its own."""
    return config.study_code or completion_code(row, config.code_prefix, secret)


def completion_info(
    row: StudySession, config: CompletionConfig, status: str, secret: str = ""
) -> CompletionInfo | None:
    """None unless the session finished the study (a screened-out session gets no code)."""
    if status != "complete":
        return None
    code = session_code(row, config, secret)
    redirect = None
    if config.mode == "redirect" and config.redirect_url:
        redirect = add_code(config.redirect_url, code)
    return CompletionInfo(mode=config.mode, code=code, redirect_url=redirect)
