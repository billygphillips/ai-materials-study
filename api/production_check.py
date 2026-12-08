"""Refuse to start a production copy that still has placeholder or weak values.

Run as `python -m api.production_check`: the `preflight` service of docker-compose.prod.yml does
it before the database is created (the database password is fixed the first time its volume is
made, so a placeholder must be caught before that). Exit code 0: the values are acceptable.
Exit code 1: one line per problem, naming the variable and never its value.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Mapping

# The placeholder text .env.production.example uses. Any value containing it is unedited.
PLACEHOLDER = "change-me"
MIN_SECRET_CHARS = 16
# The database password goes into a connection URL, so it must not need URL escaping.
PASSWORD_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

# Must be set to a real, long, random value.
REQUIRED_SECRETS = ("POSTGRES_PASSWORD", "RESEARCHER_TOKEN", "COMPLETION_SECRET")
# Optional, but if set they must not be a placeholder or short.
OPTIONAL_SECRETS = ("AGENT_TOKEN",)
# Not secret, but a placeholder here means the file was not edited.
OTHER_VALUES = ("SITE_ADDRESS", "PUBLIC_URL")


def problems(env: Mapping[str, str]) -> list[str]:
    """The reasons the environment is not fit for production (never the values themselves)."""
    found: list[str] = []
    for name in REQUIRED_SECRETS + OPTIONAL_SECRETS:
        value = env.get(name, "").strip()
        if not value:
            if name in REQUIRED_SECRETS:
                found.append(f"{name} is not set")
            continue
        if PLACEHOLDER in value.lower():
            found.append(f"{name} is still the placeholder from .env.production.example")
        elif len(value) < MIN_SECRET_CHARS:
            found.append(f"{name} is too short (use at least {MIN_SECRET_CHARS} characters)")
    password = env.get("POSTGRES_PASSWORD", "").strip()
    if password and PLACEHOLDER not in password.lower() and not PASSWORD_PATTERN.match(password):
        found.append("POSTGRES_PASSWORD may use only letters, digits, - and _")
    for name in OTHER_VALUES:
        value = env.get(name, "").strip()
        if not value:
            found.append(f"{name} is not set")
        elif PLACEHOLDER in value.lower():
            found.append(f"{name} is still the placeholder from .env.production.example")
    return found


def main() -> int:
    found = problems(os.environ)
    if not found:
        print("production settings look fine (no placeholders, secrets long enough)")
        return 0
    for line in found:
        print(f"cannot start: {line}", file=sys.stderr)
    print("Edit .env (see .env.production.example and docs/deploy.md).", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
