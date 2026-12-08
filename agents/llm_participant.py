"""A language model takes a study through the agent route, like a person or a scripted bot.

The runner starts a session as `llm_agent` (with provider, model and settings as provenance),
reads each public state the API returns, shows it to the model as text (`agents/llm_prompts.py`),
reads the answer and sends it back. Scoring, response times, quality flags and exclusions are
the server's, so the model faces the same tasks, aid conditions and scoring as people.

* Local only. The runner is a command-line tool; the deployed API never imports it or calls a
  model provider. It refuses an API address that is not on this machine unless told otherwise.
* Caps. `max_sessions` (hard limit `HARD_MAX_SESSIONS`), tokens per call, and tokens per run.
  A dry run builds the same prompts but calls no model and needs no key.
* Keys. The provider object holds the key; nothing here reads, logs or stores one.
* Unparseable answers are recorded as such and never guessed: the model is asked once more,
  and if the reply still has no clear answer the session stops where it is (it stays
  `in_progress`, so the incomplete-session rule excludes it).
* The model's reply (its reasoning before the answer) is sent as the response's scratch text,
  cut at the scratch pad limit. The server stores it only if the study records the scratch pad.
* A run can be written to a record file and imported later (`import_run`): the answers are
  replayed through the real API on a private database, so scoring is still the server's.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agents.llm_prompts import (
    PROMPT_VERSION,
    SYSTEM_PROMPT,
    StepPrompt,
    build_step,
    parse_answers,
    parse_option,
)
from agents.llm_providers import (
    Message,
    ModelReply,
    Provider,
    ProviderError,
    estimate_tokens,
    pessimistic_tokens,
    scrub,
)
from agents.scripted_bots import (
    AGENT_HEADER,
    MAX_STEPS,
    BotError,
    HttpClient,
    VirtualClock,
    _auth,
    _check,
)
from engine.state import MAX_SCRATCH_CHARS, MAX_TEXT_CHARS

HARD_MAX_SESSIONS = 100
DEFAULT_MAX_TOKENS_PER_CALL = 400
DEFAULT_MAX_TOTAL_TOKENS = 200_000
CONTEXTS = ("session", "item")
RECORD_FORMAT = "llm-run-record"
RECORD_VERSION = 1
PREFIX = "/api/agent"

CUT_OFF_REASONS = frozenset({"max_tokens", "length"})

RETRY_NOTE = (
    "Your reply did not contain a clear answer in the requested format. Reply again, ending "
    "with the answer in exactly that format."
)


class LlmRunError(RuntimeError):
    """The run cannot start or continue (bad settings, a cap, a refused address)."""


@dataclass(frozen=True)
class RunSettings:
    context: str = "session"
    temperature: float | None = None  # None: the provider's default, not sent
    max_tokens_per_call: int = DEFAULT_MAX_TOKENS_PER_CALL
    max_total_tokens: int = DEFAULT_MAX_TOTAL_TOKENS
    max_sessions: int = 1

    def check(self) -> None:
        if self.context not in CONTEXTS:
            raise LlmRunError(f"--context must be one of {', '.join(CONTEXTS)}")
        if not 1 <= self.max_sessions <= HARD_MAX_SESSIONS:
            raise LlmRunError(f"--sessions must be between 1 and {HARD_MAX_SESSIONS}")
        if self.max_tokens_per_call < 1 or self.max_total_tokens < 1:
            raise LlmRunError("token caps must be at least 1")
        if self.temperature is not None and not 0 <= self.temperature <= 2:
            raise LlmRunError("--temperature must be between 0 and 2")


def agent_info(
    provider: Provider,
    settings: RunSettings,
    *,
    recorded: bool = False,
    label: str | None = None,
) -> dict[str, Any]:
    """The provenance stored with each session. Provider, model, host and settings only."""
    return {
        "provider": provider.name,
        "model": provider.model,
        "endpoint_host": provider.endpoint_host,
        "temperature": settings.temperature,
        "max_tokens_per_call": settings.max_tokens_per_call,
        "prompt_version": PROMPT_VERSION,
        "context": settings.context,
        "recorded": recorded,
        "label": label,
    }


# Budget ------------------------------------------------------------------------------------


MIN_CALL_OUTPUT = 20  # a call that cannot be allowed at least this many tokens is not made


@dataclass
class Budget:
    """Tokens used so far in a run, against the cap.

    The cap is hard. Before a call the runner estimates the prompt pessimistically (two
    characters a token), scaled up by the worst ratio the provider has reported so far, and
    allows the model only as many output tokens as fit in what is left. After the call the
    provider's own counts are added. If the remaining budget cannot fit a minimal call the run
    stops. The one thing it cannot know is a prompt that a tokenizer counts at more than the
    scaled estimate for the first time: the scaling makes that a one-off and small."""

    max_total: int
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    estimated_calls: int = 0  # calls whose token counts we estimated
    ratio: float = 1.0  # worst reported-to-estimated prompt tokens seen so far (at least 1)

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens

    def output_allowance(self, prompt_estimate: int, per_call_cap: int) -> int | None:
        """Output tokens the next call may use, or None if it cannot be made."""
        scaled = int(prompt_estimate * self.ratio) + 1
        allowed = min(per_call_cap, self.max_total - self.total - scaled)
        return allowed if allowed >= min(MIN_CALL_OUTPUT, per_call_cap) else None

    def add(self, reply: ModelReply, prompt_estimate: int = 0) -> None:
        self.input_tokens += reply.input_tokens
        self.output_tokens += reply.output_tokens
        self.calls += 1
        self.estimated_calls += reply.estimated
        if prompt_estimate > 0 and not reply.estimated:
            self.ratio = max(self.ratio, reply.input_tokens / prompt_estimate)


# Playing a session ----------------------------------------------------------------------


@dataclass
class Decision:
    """What to send for a question step, and what to keep in the run record."""

    payload: dict[str, Any] | None  # None: the answer was unusable; the session stops here
    record: dict[str, Any]
    seconds: float = 0.0  # time to let pass on a virtual clock


@dataclass
class SessionResult:
    participant_id: str
    status: str = "in_progress"
    steps: list[dict[str, Any]] = field(default_factory=list)
    stopped: str | None = None  # why the session ended early, if it did
    seed: int | None = None  # the server's selection seed (not shown to the model)
    started: bool = False  # False if the start itself failed


def step_key(prompt: StepPrompt) -> str:
    """Identifies a question step by what it shows (not by position: the server randomises
    the order), so a recorded answer can be matched to the same step later."""
    material = json.dumps(
        [prompt.kind, prompt.body, [list(o) for o in prompt.options]], sort_keys=True
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()[:20]


def play_session(
    client: HttpClient,
    study_id: str,
    start_body: dict[str, Any],
    *,
    agent_token: str,
    clock: Any,
    on_info: Callable[[StepPrompt], None],
    answer: Callable[[StepPrompt, dict[str, Any]], Decision],
    info_seconds: float = 5.0,
    result: SessionResult | None = None,
) -> SessionResult:
    """Start a session and answer steps until the study ends or an answer is unusable.

    `result` may be passed in: it is filled as the session goes, so the caller still has the
    steps so far if an exception (a cap, a provider error) ends the session early."""
    started = _check(
        client.post(
            f"{PREFIX}/studies/{study_id}/sessions",
            json=start_body,
            headers={AGENT_HEADER: agent_token},
        ),
        "start",
    )
    token, revision, state = started["token"], started["revision"], started["state"]
    result = result or SessionResult(participant_id=start_body["participant_id"])
    result.seed, result.started = started.get("seed"), True
    steps = 0
    while state["status"] == "in_progress" and steps < MAX_STEPS:
        prompt = build_step(state)
        if prompt.expects in ("option", "answers", "text"):
            decision = answer(prompt, state)
            if decision.record:
                result.steps.append(
                    {"kind": prompt.kind, "key": step_key(prompt)} | decision.record
                )
            if decision.payload is None:
                result.stopped = decision.record.get("reason") or (
                    f"no usable answer at a {prompt.kind} step"
                )
                break
            payload = decision.payload
            if isinstance(clock, VirtualClock):
                clock.wait(decision.seconds)
        else:
            on_info(prompt)
            payload = {"consent": True} if prompt.kind == "consent" else {}
            if isinstance(clock, VirtualClock):
                clock.wait(info_seconds)
        body = _check(
            client.post(
                f"{PREFIX}/session/advance",
                json={"revision": revision, "payload": payload},
                headers=_auth(token, agent_token),
            ),
            f"advance at {prompt.kind}",
        )
        revision, state = body["revision"], body["state"]
        steps += 1
    result.status = state["status"]
    return result


# The model's side -----------------------------------------------------------------------


class CapReached(LlmRunError):
    """The token cap for the run would be passed by the next call."""


class ModelPlayer:
    """Turns question steps into model calls, keeping the conversation if the context is
    `session`. With `dry_run` it builds and counts the prompts but makes no call."""

    def __init__(
        self,
        provider: Provider | None,
        settings: RunSettings,
        budget: Budget,
        *,
        dry_run: bool = False,
        echo: Callable[[str], None] | None = None,
        dry_answers: dict[str, str] | None = None,
    ) -> None:
        self.dry_answers = dry_answers
        if provider is None and not dry_run:
            raise LlmRunError("a provider is needed unless this is a dry run")
        self.provider, self.settings, self.budget = provider, settings, budget
        self.dry_run, self.echo = dry_run, echo
        self.history: list[Message] = []
        self.pending: list[str] = []  # steps shown but not yet sent (the next call carries them)
        self.planned_input_tokens = 0
        self.unparseable: list[str] = []

    def new_session(self) -> None:
        self.history, self.pending = [], []

    def see(self, prompt: StepPrompt) -> None:
        """A step with nothing to answer: kept to send with the next question."""
        if self.settings.context == "session" and prompt.message.strip():
            self.pending.append(prompt.message)

    def _call(self, messages: list[Message], prompt: StepPrompt) -> ModelReply:
        cap = self.settings.max_tokens_per_call
        if self.dry_run:
            size = estimate_tokens(SYSTEM_PROMPT + "".join(m.content for m in messages))
            self.planned_input_tokens += size
            self.budget.calls += 1
            if self.echo:
                self.echo(f"--- call {self.budget.calls}, {prompt.kind} step ---")
                for m in messages:
                    self.echo(f"[{m.role}]\n{m.content}")
            return ModelReply(prompt.first_answer_reply(self.dry_answers), size, 0)
        estimate = pessimistic_tokens(SYSTEM_PROMPT + "".join(m.content for m in messages))
        allowed = self.budget.output_allowance(estimate, cap)
        if allowed is None:
            raise CapReached(
                f"stopping: the {self.budget.max_total}-token cap leaves no room for another "
                f"call ({self.budget.total} used)"
            )
        assert self.provider is not None
        reply = self.provider.send(
            SYSTEM_PROMPT, messages, max_tokens=allowed, temperature=self.settings.temperature
        )
        self.budget.add(reply, estimate)
        return reply

    def answer(self, prompt: StepPrompt, state: dict[str, Any]) -> Decision:  # noqa: ARG002
        in_session = self.settings.context == "session"
        user = "\n\n---\n\n".join([*self.pending, prompt.message])
        messages = (
            [*self.history, Message("user", user)]
            if in_session
            else [Message("user", prompt.message)]
        )
        seconds, calls, tokens_in, tokens_out = 0.0, 0, 0, 0
        parsed: Any = None
        reply = self._call(messages, prompt)
        for attempt in range(2):
            calls += 1
            seconds += reply.seconds
            tokens_in += reply.input_tokens
            tokens_out += reply.output_tokens
            parsed = self._parse(prompt, reply.text)
            if parsed is not None or prompt.expects == "text" or attempt == 1:
                break
            messages = [*messages, Message("assistant", reply.text), Message("user", RETRY_NOTE)]
            reply = self._call(messages, prompt)
        text = scrub(reply.text)  # never store a key a model echoed
        cut_off = reply.stop_reason in CUT_OFF_REASONS
        record = {
            "reply": text,
            "calls": calls,
            "seconds": round(seconds, 3),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "stop_reason": reply.stop_reason,
            "parsed": parsed is not None,
            "outcome": "answered"
            if parsed is not None
            else ("cut_off_before_answer" if cut_off else "unreadable"),
        }
        if parsed is None:
            self.unparseable.append(prompt.kind)
            record["reason"] = (
                f"reply cut off at the token cap before an answer ({prompt.kind} step)"
                if cut_off
                else f"unreadable answer ({prompt.kind} step)"
            )
            return Decision(None, record, seconds)
        if in_session:
            self.history = [*messages, Message("assistant", text)]
            self.pending = []
        return Decision(self._payload(prompt, parsed, text), record, seconds)

    @staticmethod
    def _parse(prompt: StepPrompt, text: str) -> Any:
        if prompt.expects == "option":
            return parse_option(text, prompt.options)
        if prompt.expects == "answers":
            return parse_answers(text, prompt.questions)
        return text.strip() or "(no reply)"

    @staticmethod
    def _payload(prompt: StepPrompt, parsed: Any, reply: str) -> dict[str, Any]:
        if prompt.expects == "option":
            return {"option": parsed, "scratch": reply[:MAX_SCRATCH_CHARS]}
        if prompt.expects == "answers":
            return {"answers": parsed}
        return {"text": parsed[:MAX_TEXT_CHARS]}


# A run ----------------------------------------------------------------------------------


@dataclass
class RunReport:
    results: list[SessionResult]
    budget: Budget
    stopped: str | None = None  # why the whole run stopped early
    unparseable: list[str] = field(default_factory=list)
    stopped_sessions: list[tuple[str, str]] = field(default_factory=list)  # (id, reason)
    planned_input_tokens: int = 0  # dry run only


def run_sessions(
    client: HttpClient,
    study_id: str,
    provider: Provider | None,
    settings: RunSettings,
    *,
    agent_token: str,
    clock: Any,
    dry_run: bool = False,
    run_id: str | None = None,
    experiment_id: str = "llm-run",
    label: str | None = None,
    echo: Callable[[str], None] | None = None,
    dry_answers: dict[str, str] | None = None,
) -> RunReport:
    """Run `settings.max_sessions` sessions.

    An unreadable answer ends that session only (it is recorded and the next session starts).
    The token cap, a provider error that survives its retries, or an API error ends the run:
    the report and the record then still hold every session so far, the cut-off one marked
    with the reason."""
    settings.check()
    budget = Budget(settings.max_total_tokens)
    run_id = run_id or datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    player = ModelPlayer(
        provider, settings, budget, dry_run=dry_run, echo=echo, dry_answers=dry_answers
    )
    results: list[SessionResult] = []
    report = RunReport(results, budget)
    for index in range(settings.max_sessions):
        player.new_session()
        slug = (provider.model if provider else "dry-run").replace("/", "-").replace(":", "-")
        start_body = {
            "participant_id": f"llm-{slug}-{run_id}-{index:03d}"[:200],
            "experiment_id": experiment_id,
            "participant_type": "llm_agent",
            "agent_info": agent_info(provider, settings, label=label)
            if provider
            else {
                "provider": "dry-run",
                "model": "none",
                "prompt_version": PROMPT_VERSION,
                "context": settings.context,
            },
        }
        result = SessionResult(participant_id=start_body["participant_id"])
        results.append(result)
        try:
            play_session(
                client,
                study_id,
                start_body,
                agent_token=agent_token,
                clock=clock,
                on_info=player.see,
                answer=player.answer,
                result=result,
            )
        except (CapReached, ProviderError, BotError) as exc:
            # Finish cleanly: the sessions so far (this one included, marked) stay in the
            # report and the record; the run stops.
            reason = scrub(str(exc))
            result.stopped = reason
            if not result.started:
                result.status = "not_started"
            report.stopped = f"session {index + 1}: {reason}"
            break
        if result.stopped:  # an unusable answer ends this session only
            report.stopped_sessions.append((result.participant_id, result.stopped))
    report.unparseable = player.unparseable
    report.planned_input_tokens = player.planned_input_tokens
    return report


# Records and imports --------------------------------------------------------------------


def write_record(
    path: Path | str,
    report: RunReport,
    provider: Provider,
    settings: RunSettings,
    *,
    study_id: str,
    label: str,
    is_fake: bool,
) -> None:
    """Write the run as a record file (the answers and the model's replies, no key)."""
    record = {
        "format": RECORD_FORMAT,
        "format_version": RECORD_VERSION,
        "label": label,
        "is_fake": is_fake,
        "study_id": study_id,
        "recorded_at": datetime.now(UTC).isoformat(),
        "agent_info": agent_info(provider, settings, recorded=True, label=label),
        "sessions": [
            {
                "participant_id": r.participant_id,
                "status": r.status,
                "stopped": r.stopped,
                "seed": r.seed,
                "steps": r.steps,
            }
            for r in report.results
        ],
    }
    Path(path).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class RecordError(ValueError):
    """The record file is not one this version can import, or does not fit the study."""


def load_record(path: Path | str) -> dict[str, Any]:
    try:
        record = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RecordError(f"cannot read the record: {exc}") from None
    if not isinstance(record, dict) or record.get("format") != RECORD_FORMAT:
        raise RecordError("this is not an llm-run-record file")
    if record.get("format_version") != RECORD_VERSION:
        raise RecordError(f"unsupported record version {record.get('format_version')!r}")
    if not record.get("label") or not isinstance(record.get("agent_info"), dict):
        raise RecordError("a record needs a label and agent_info: say what it is")
    return record


def replay_session(
    client: HttpClient,
    study_id: str,
    recorded: dict[str, Any],
    info: dict[str, Any],
    *,
    agent_token: str,
    clock: Any,
    experiment_id: str,
) -> SessionResult:
    """Play one recorded session through the API. Each question step must match a recorded
    step (same text and options); otherwise the record does not fit this study."""
    by_key: dict[str, list[dict[str, Any]]] = {}
    for step in recorded["steps"]:
        by_key.setdefault(step["key"], []).append(step)

    def answer(prompt: StepPrompt, state: dict[str, Any]) -> Decision:  # noqa: ARG001
        queue = by_key.get(step_key(prompt))
        if not queue and recorded.get("stopped"):  # the recorded session was cut off here
            return Decision(None, {}, 0.0)
        if not queue:
            raise RecordError(
                f"{recorded['participant_id']}: the study shows a {prompt.kind} step that this "
                "record has no answer for (a different study version, aid or item selection)"
            )
        step = queue.pop(0)
        seconds = float(step.get("seconds", 0))
        if not step.get("parsed", True):
            return Decision(None, step, seconds)
        parsed = ModelPlayer._parse(prompt, step["reply"])
        return Decision(ModelPlayer._payload(prompt, parsed, step["reply"]), step, seconds)

    start_body = {
        "participant_id": recorded["participant_id"],
        "experiment_id": experiment_id,
        "participant_type": "llm_agent",
        "agent_info": info,
    }
    return play_session(
        client,
        study_id,
        start_body,
        agent_token=agent_token,
        clock=clock,
        on_info=lambda _: None,
        answer=answer,
    )


def import_run(
    database_url: str,
    record_path: Path | str,
    config: str,
    *,
    study_root: Path | str = ".",
) -> dict[str, Any]:
    """Replay a recorded run into a private SQLite database through the real API.

    The sessions are stored as `llm_agent` with the record's provenance (`recorded: true` and
    its label), scored by the server. Refuses a database that is not SQLite and a live study.
    Nothing here makes a model call. Returns counts by session status."""
    from agents.harness import make_app
    from engine.config import load_config

    record = load_record(record_path)
    if not database_url.startswith("sqlite"):
        raise RecordError("refusing a database that is not SQLite: imports go into a private file")
    loaded, _ = load_config(Path(study_root) / config)
    if loaded.mode != "demo":
        raise RecordError(
            f"{config} is mode: {loaded.mode}; recorded runs go into demo studies only"
        )
    if loaded.study_id != record["study_id"]:
        raise RecordError(f"the record is for study {record['study_id']}, not {loaded.study_id}")
    # The recorded seeds make the replayed sessions show the same items and aids; the
    # counterbalancing cell follows the order of starts, so record from a fresh database.
    seeds = iter(s["seed"] for s in record["sessions"] if s.get("status") != "not_started")
    api = make_app(
        database_url,
        configs=[config],
        study_root=study_root,
        unlimited_starts=True,
        clock_start=datetime(2026, 12, 1, 12, 0, tzinfo=UTC),
        session_seed=lambda: next(seeds),
    )
    counts: dict[str, int] = {}
    try:
        for recorded in record["sessions"]:
            if recorded.get("status") == "not_started":
                continue
            result = replay_session(
                api.client,
                loaded.study_id,
                recorded,
                record["agent_info"],
                agent_token=api.agent_token,
                clock=api.clock,
                experiment_id="llm-recorded-run",
            )
            counts[result.status] = counts.get(result.status, 0) + 1
    except BotError as exc:
        raise RecordError(str(exc)) from None
    finally:
        api.app.state.engine.dispose()  # type: ignore[attr-defined]
    return {"label": record["label"], "sessions": counts}
