"""Scripted bots that take a study through the real API.

A bot is a small script that plays a participant: it starts a session, reads each public
state the API returns and answers it, until the study ends or the bot gives up. Bots exist
to pilot a study, to run in continuous integration and to build the shared demo dataset. They
go through the real routes, so scoring, response times, quality flags and exclusions are the
server's own; nothing is written to the database behind the API's back.

Five kinds (all seeded: the same seed and index always behave the same):

* `attentive`: declared, reads the attention instruction, human-like timing (a few seconds to
  half a minute per item). Should raise no quality flag.
* `inattentive`: declared, answers at random and ignores the attention instruction, with
  human-like timing. Should fail the attention check.
* `too_fast`: declared, answers each item in about a second. Should be flagged as too fast.
* `quitter`: declared, behaves like `attentive`, then stops partway. The session stays in
  progress, so the incomplete-session exclusion applies.
* `undeclared`: NOT declared. Uses the participant route and pretends to be a person, but fills
  the hidden honeypot field, reports paste events and answers every item in about one second
  with almost no variation. Only the quality flags can catch it; its label says "human".

The four declared kinds use the agent route and the agent token and are stored as `bot`. The
undeclared bot is the test of the detection described in design section 8: it should be flagged,
never trusted.

Bots never see an answer key (the API sends none). Their answers to puzzles are random choices
among the options: they test the pipeline, not puzzle solving. The attention check is answered
by reading the public text, the way a person would. The comprehension check is answered from
the answers the caller passes in (the researcher's own config, which the harness reads; the API
never sends them). Without them a bot picks the first option and is probably screened out,
which the study's rules then handle.

Time. Response times are measured by the server from the moment it sends a step. A bot
that wants to "think for 14 seconds" waits through a `Clock`: `RealClock` really sleeps (use it
against a deployed API); `VirtualClock` only moves a pretend time forward, and the app, built
with that clock (`create_app(settings, clock=clock.now)`), uses the same pretend time. That is
how a test or the demo dataset builder runs bots that look human in a fraction of a second.
"""

from __future__ import annotations

import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, Protocol

BotKind = Literal["attentive", "inattentive", "too_fast", "quitter", "undeclared"]
BOT_KINDS: tuple[BotKind, ...] = ("attentive", "inattentive", "too_fast", "quitter", "undeclared")
DECLARED_KINDS: tuple[BotKind, ...] = ("attentive", "inattentive", "too_fast", "quitter")

AGENT_HEADER = "X-Agent-Token"
MAX_STEPS = 300  # a bot never loops forever on an unexpected state


class BotError(RuntimeError):
    """The API refused a bot's request. The message never contains a token."""


class HttpClient(Protocol):
    """The two methods bots use; an `httpx.Client` or a FastAPI `TestClient` fits."""

    def get(self, url: str, **kwargs: Any) -> Any: ...

    def post(self, url: str, **kwargs: Any) -> Any: ...


# Clocks ---------------------------------------------------------------------------------


class RealClock:
    """Time as it is: waiting really waits."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def wait(self, seconds: float) -> None:
        time.sleep(seconds)


class VirtualClock:
    """A pretend clock that only moves when a bot waits. Give `now` to `create_app`."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def wait(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)


Clock = RealClock | VirtualClock


# What each kind does ---------------------------------------------------------------------


@dataclass(frozen=True)
class Behaviour:
    declared: bool
    reads_attention: bool  # follows the attention instruction
    quits: bool
    item_seconds: Callable[[random.Random], float]
    other_seconds: float = 5.0  # time on every step that is not a puzzle
    honeypot: bool = False
    pastes: bool = False


def _human_seconds(rng: random.Random) -> float:
    """Right-skewed, median about 14 s, never under 4 s (above the usual 3 s limit)."""
    return max(4.0, rng.lognormvariate(2.64, 0.5))


BEHAVIOURS: dict[BotKind, Behaviour] = {
    "attentive": Behaviour(
        declared=True, reads_attention=True, quits=False, item_seconds=_human_seconds
    ),
    "inattentive": Behaviour(
        declared=True, reads_attention=False, quits=False, item_seconds=_human_seconds
    ),
    "too_fast": Behaviour(
        declared=True,
        reads_attention=True,
        quits=False,
        item_seconds=lambda rng: rng.uniform(0.4, 1.5),
    ),
    "quitter": Behaviour(
        declared=True, reads_attention=True, quits=True, item_seconds=_human_seconds
    ),
    "undeclared": Behaviour(
        declared=False,
        reads_attention=False,
        quits=False,
        item_seconds=lambda rng: rng.uniform(0.98, 1.02),  # near-constant: a script's rhythm
        other_seconds=1.0,
        honeypot=True,
        pastes=True,
    ),
}


@dataclass(frozen=True)
class BotRun:
    """What one bot did, for reports and tests."""

    kind: BotKind
    participant_id: str
    declared: bool
    status: str  # the session's status at the end: complete, in_progress or screened_out
    items_answered: int
    steps: int


# Reading the public text -----------------------------------------------------------------

_SAYS = re.compile(r"option that says ([^.,;:!?\n]+)", re.IGNORECASE)


def attention_choice(prompt: str, options: list[dict]) -> str | None:
    """The option an attention instruction asks for ("choose the option that says Blue")."""
    match = _SAYS.search(prompt)
    if match is None:
        return None
    wanted = match.group(1).strip().lower()
    for option in options:
        if option["text"].strip().lower() == wanted:
            return option["id"]
    return None


# Running one bot -------------------------------------------------------------------------


def _auth(session_token: str, agent_token: str | None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {session_token}"}
    if agent_token is not None:
        headers[AGENT_HEADER] = agent_token
    return headers


def _check(response: Any, what: str) -> dict:
    if response.status_code >= 300:
        try:
            detail = response.json().get("detail")
        except Exception:  # noqa: BLE001  any non-JSON body
            detail = None
        reason = detail if isinstance(detail, str) else ""
        raise BotError(f"{what}: HTTP {response.status_code} {reason}".strip())
    return response.json()


def run_bot(
    client: HttpClient,
    study_id: str,
    kind: BotKind,
    *,
    index: int,
    seed: int,
    clock: Clock,
    agent_token: str | None = None,
    comprehension: dict[str, str] | None = None,
    experiment_id: str = "scripted-bots",
) -> BotRun:
    """Play one bot through a study. Declared kinds need `agent_token`."""
    behaviour = BEHAVIOURS[kind]
    plan = random.Random(f"{seed}:{kind}:{index}:plan")  # decisions made once per bot
    participant_id = f"bot-{kind}-{seed}-{index:03d}"
    if behaviour.declared:
        if not agent_token:
            raise BotError(f"a {kind} bot is declared: it needs the agent token")
        prefix, start_headers = "/api/agent", {AGENT_HEADER: agent_token}
        session_token_header = agent_token
    else:
        prefix, start_headers, session_token_header = "/api", {}, None

    started = _check(
        client.post(
            f"{prefix}/studies/{study_id}/sessions",
            json={"participant_id": participant_id, "experiment_id": experiment_id},
            headers=start_headers,
        ),
        "start",
    )
    token, revision, state = started["token"], started["revision"], started["state"]
    advance_url = f"{prefix}/session/advance"

    items_answered = steps = 0
    seen: dict[str, int] = {}
    n_items: int | None = None
    stop_after: int | None = None

    while state["status"] == "in_progress" and steps < MAX_STEPS:
        step = state["kind"]
        # One random stream per (kind of step, how many of that kind so far), so a bot's timing
        # and choices do not depend on the order the server happened to pick (it randomises
        # the order of blocks and items for each session).
        seen[step] = seen.get(step, 0) + 1
        stream = f"{seed}:{kind}:{index}:{step}:{seen[step]}"
        rng = random.Random(stream + ":choice")
        timing = random.Random(stream + ":time")
        payload: dict[str, Any] = {}
        if step in ("practice", "item"):
            item = state["item"]
            options = item["options"]
            wanted = attention_choice(item["prompt"], options) if step == "item" else None
            if wanted is not None and behaviour.reads_attention:
                choice = wanted
            elif wanted is not None:  # a careless bot ignores the instruction, on purpose
                choice = rng.choice([o["id"] for o in options if o["id"] != wanted])
            else:
                choice = rng.choice(options)["id"]
            payload = {"option": choice}
            if step == "item":
                if n_items is None:
                    n_items = state["progress"]["total"]
                    if behaviour.quits:
                        stop_after = plan.randint(max(1, n_items // 3), max(1, n_items * 2 // 3))
                if stop_after is not None and items_answered >= stop_after:
                    break  # the bot walks away: the session stays in progress
                if behaviour.honeypot and state.get("honeypot_field"):
                    payload["honeypot"] = "https://example.invalid"
                if behaviour.pastes and "paste" in (state.get("log_events") or []):
                    payload["events"] = [{"kind": "paste", "at": clock.now().isoformat()}]
        elif step == "consent":
            payload = {"consent": True}
        elif step == "comprehension":
            known = comprehension or {}
            payload = {
                "answers": {
                    q["id"]: known.get(q["id"], q["options"][0]["id"])
                    for q in state["comprehension_questions"]
                }
            }
        elif step in ("recall", "final"):
            payload = {"text": "no comment"}

        clock.wait(behaviour.item_seconds(timing) if step == "item" else behaviour.other_seconds)
        body = _check(
            client.post(
                advance_url,
                json={"revision": revision, "payload": payload},
                headers=_auth(token, session_token_header),
            ),
            f"advance at {step}",
        )
        revision, state = body["revision"], body["state"]
        steps += 1
        if step == "item":
            items_answered += 1
    return BotRun(
        kind=kind,
        participant_id=participant_id,
        declared=behaviour.declared,
        status=state["status"],
        items_answered=items_answered,
        steps=steps,
    )
