"""The participant allowlist: who may start a session in a study.

The list lives either inline in the config (`participants.allowlist`) or in a text file the
config points to (`participants.allowlist_file`, one id per line, relative to the repo root).
The file keeps a long recruitment list out of the config text and out of the config hash;
the cost is that changing the file does not change the hash (documented in docs/deploy.md).
Neither form is ever sent to the browser or put in the export bundle.
"""

from __future__ import annotations

from pathlib import Path

from engine.config import StudyConfig

MAX_ID_CHARS = 200  # same limit as the ids a participant sends
MAX_IDS = 100_000


class AllowlistError(ValueError):
    """The allowlist is unreadable or holds an unusable id."""


def clean_id(value: str) -> str:
    """Trim, then require 1 to 200 printable characters (the rule for ids sent at start)."""
    value = value.strip()
    if not value or len(value) > MAX_ID_CHARS or not value.isprintable():
        raise AllowlistError("an id must be 1 to 200 printable characters")
    return value


def read_allowlist(config: StudyConfig, root: str | Path) -> frozenset[str] | None:
    """The allowed ids, or None when the study is open. Raises AllowlistError (the message
    never repeats an id) when the list is empty, too long, or its file cannot be read."""
    participants = config.participants
    if participants.allowlist is not None:
        raw: list[str] = list(participants.allowlist)
        where = "participants.allowlist"
    elif participants.allowlist_file is not None:
        where = f"participants.allowlist_file ({participants.allowlist_file})"
        try:
            text = (Path(root) / participants.allowlist_file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise AllowlistError(f"{where}: cannot read the file") from exc
        raw = [
            line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")
        ]
    else:
        return None
    if not raw:
        raise AllowlistError(f"{where}: the list is empty, so nobody could start")
    if len(raw) > MAX_IDS:
        raise AllowlistError(f"{where}: more than {MAX_IDS} ids")
    try:
        return frozenset(clean_id(item) for item in raw)
    except AllowlistError as exc:
        raise AllowlistError(f"{where}: {exc}") from exc
