"""The session state machine.

A session is a fixed list of steps (consent, instructions, practice, ...). The state says
which step the participant is on and what they have answered so far. `advance` moves one
step along the list; it never decides what comes next, because the whole list is built once
in `make_state`. That makes the flow easy to read, test and resume.

Design choices, in short:

* **Frozen and replaced.** `SessionState` is a frozen (read-only) model. `advance` returns a
  new state and leaves the old one untouched, so a stored state is never half-updated and a
  test can keep the "before" state to compare.
* **Frozen content.** `make_state` resolves every selected item and aid (answer keys
  included) and the worked examples of the aided blocks into the state and records SHA-256
  hashes of the problems file, the aid library and the worked examples file.
  Scoring uses the frozen items and never re-reads files that may have changed.
  The global random state is never stored: all randomness came from the seed (`engine/select.py`).
* **Revisions.** Each state has a revision number. The client sends the revision it saw.
  A different revision is rejected, except a retry of the submit that was just applied
  (same payload, one revision behind), which returns the state unchanged. This makes a
  double click or a network retry harmless.
* **Answer keys never reach the client.** `public_state` builds the client's view from
  separate public models that have no field for an answer key (see `PublicItem`). The one
  exceptions are `PracticeFeedback`, shown for a practice item right after it was answered,
  and the worked example step, which shows a solved example and its answer on purpose (an
  example is teaching, not a test; its puzzle is never a scored item).
* **Server-side time.** Response times are measured from when the server showed the step to
  when it received the submit, using the `now` the caller passes in (timezone-aware).

Comprehension check failure (documented decision): a failed attempt is recorded and the
participant tries again until `max_attempts` is used up. If `must_pass` is true the session
then ends with status `screened_out` and `advance` refuses further steps. If `must_pass` is
false, a failed attempt is recorded but the participant continues. The public state of a
failed attempt says only that not all answers were correct; it lists the wrong question ids
only when `show_wrong_questions` is true (default false: with as many attempts as options,
the ids would let a guesser pass by elimination). The server scores the
attempt from the questions in the config; the client sends only chosen option ids.
"""

from __future__ import annotations

import hashlib
import json
import string
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, ConfigDict, Field, ValidationError

from engine.aids import Aid, AidSource, combined_aid_sha256
from engine.base import FrozenModel
from engine.config import NO_AID, ComprehensionCheck, ScratchPad, StudyConfig, config_hash
from engine.design import Cell, build_cells
from engine.examples import WorkedExample
from engine.instructions import build_instructions
from engine.materials import Item, MaterialsError, Option
from engine.scoring import PracticeFeedback, ScoringError, practice_feedback, score
from engine.select import Selection, select
from engine.step_text import (
    complete_text,
    comprehension_text,
    consent_text,
    feedback_text,
    final_text,
    recall_text,
    screened_out_text,
)
from engine.study_materials import StudyMaterials, load_study_materials
from engine.validate import validate_loaded_study

MAX_SCRATCH_CHARS = 5000  # scratch pad text above this is an error, not silently cut
MAX_TEXT_CHARS = 1000  # recall and final question answers
MAX_EVENTS_PER_STEP = 200  # browser events kept per submit; extras are counted, not stored
MAX_HONEYPOT_CHARS = 100  # stored honeypot text is cut here (only "is it filled" matters)

StepKind = Literal[
    "consent",
    "instructions",
    "practice",
    "comprehension",
    "aid",
    "example",
    "item",
    "recall",
    "feedback",
    "final",
    "complete",
]
Status = Literal["in_progress", "complete", "screened_out"]


class StateError(ValueError):
    """Base class for all state machine errors."""


class StartError(StateError):
    """A session cannot be started (study invalid, live with fake materials, bad cell...)."""


class PayloadError(StateError):
    """The submitted payload is not valid for the current step."""


class StaleRevisionError(StateError):
    """The client's revision is not the current one."""


class SessionClosedError(StateError):
    """The session is complete or screened out; nothing more can be submitted."""


# ---------------------------------------------------------------- state models


class Step(FrozenModel):
    """One entry of the fixed step list."""

    kind: StepKind = Field(description="What the participant does in this step.")
    block_index: int | None = Field(
        default=None, description="Block (0-based) the step belongs to; null outside blocks."
    )
    aided: bool | None = Field(
        default=None, description="Whether the block is aided; null outside blocks."
    )
    item_id: str | None = Field(default=None, description="Item shown (practice and item steps).")
    arm: str | None = Field(
        default=None,
        description="Aid arm of the block (`no_aid` for an unaided block) in a study with aid "
        "arms; null outside blocks and in a study without arms.",
    )
    aid_id: str | None = Field(
        default=None,
        description="Aid shown: the block's aid (aid steps, and item steps when aid_display "
        "attaches it to each item) or the item's own aid (per_item selection). Never set for "
        "practice or unaided items. The attention item gets the same as the scored items of "
        "its block.",
    )
    example_id: str | None = Field(
        default=None, description="Worked example shown (example steps)."
    )
    name: str | None = Field(default=None, description="Question name for final steps.")
    is_practice: bool = Field(default=False, description="True for practice items.")
    is_attention: bool = Field(default=False, description="True for the attention item.")


class ComprehensionAnswer(FrozenModel):
    """One chosen option in a comprehension attempt."""

    question_id: str = Field(description="Comprehension question answered.")
    option_id: str = Field(description="Option the participant chose.")


class ComprehensionAttempt(FrozenModel):
    """One comprehension attempt. Not a scored puzzle item."""

    attempt: int = Field(ge=1, description="Attempt number, starting at 1.")
    answers: tuple[ComprehensionAnswer, ...] = Field(description="Chosen option per question.")
    wrong_question_ids: tuple[str, ...] = Field(
        description="Questions answered wrongly; empty if the attempt passed."
    )


class RecordedEvent(FrozenModel):
    """One browser event the client reported (paste, copy, blur, visibility)."""

    kind: Literal["paste", "copy", "blur", "visibility"] = Field(description="What happened.")
    at: AwareDatetime = Field(description="When the browser saw it (UTC, client clock).")


class Response(FrozenModel):
    """What the participant submitted for one step."""

    step_index: int = Field(description="Index of the step in the session's step list.")
    step_kind: StepKind = Field(description="Kind of the step answered.")
    item_id: str | None = Field(default=None, description="Item answered, if any.")
    block_index: int | None = Field(default=None, description="Block of the item, if any.")
    task_type: str | None = Field(
        default=None,
        description="Task type of the item's block. Null for the attention item, which "
        "belongs to no task type.",
    )
    aided: bool | None = Field(default=None, description="Whether the item's block was aided.")
    arm: str | None = Field(
        default=None,
        description="Aid arm of the item's block (`no_aid` when it had no aid), frozen from the "
        "cell. Null for practice and non-item steps and in a study without aid arms. The "
        "attention item has the arm of its block.",
    )
    aid_source: AidSource | None = Field(
        description="Source (ai, human, generic, none) of the aid shown with this step, frozen "
        "from the aid library. none when no aid was shown (unaided blocks, practice and "
        "non-item steps). The attention item of an aided block has the block's aid source. "
        "Null means unknown: recorded before aid sources existed (only in "
        "sessions started by an older version). Always set explicitly for new responses.",
    )
    chosen_option: str | None = Field(default=None, description="Option id chosen, if any.")
    correct: bool | None = Field(
        default=None,
        description="Scored items only. Null for practice and attention items and non-items.",
    )
    value: str | None = Field(
        default=None,
        description="Text answer (recall, final), or consent / comprehension outcome.",
    )
    comprehension: ComprehensionAttempt | None = Field(
        default=None, description="Details of a comprehension attempt (comprehension steps only)."
    )
    response_ms: int | None = Field(
        default=None,
        ge=0,
        description="Milliseconds from the step shown to the submit; null if the clock went "
        "backwards (see clock_skew).",
    )
    clock_skew: bool = Field(
        default=False,
        description="True if the submit time was before the step was shown. The time is then "
        "unknown, not 0, so quality flags must not count it as too fast.",
    )
    is_practice: bool = Field(default=False, description="Practice response: never scored.")
    is_attention: bool = Field(default=False, description="Attention-check response.")
    scratch_text: str | None = Field(
        default=None,
        description="Scratch pad working. Stored only if flow.scratch_pad.record; never scored.",
    )
    events: tuple[RecordedEvent, ...] = Field(
        default=(),
        description="Browser events reported with this submit, only the kinds in "
        "checks.log_events, at most MAX_EVENTS_PER_STEP. Never shown to the participant.",
    )
    events_dropped: int = Field(
        default=0, ge=0, description="Events not stored because of the cap on events per step."
    )
    honeypot: str | None = Field(
        default=None,
        description="Value of the hidden honeypot field on item steps (cut to "
        "MAX_HONEYPOT_CHARS); null if it was not sent or checks.honeypot_field is off. Real "
        "participants never see the field, so any text in it points to a bot.",
    )
    timestamp: AwareDatetime = Field(description="When the server received the submit (UTC).")


class SessionState(FrozenModel):
    """Everything about one session, server-side. Contains answer keys: never send it."""

    config: StudyConfig = Field(description="The config the session was started with, frozen.")
    config_hash: str = Field(description="SHA-256 of the normalised config.")
    problems_sha256: str = Field(description="SHA-256 of the problems file at session start.")
    aid_library_sha256: str = Field(
        description="SHA-256 of the aid library at session start. With aid arms: one hash that "
        "covers every arm's library and the arm it belongs to."
    )
    aid_library_sha256_by_arm: dict[str, str] | None = Field(
        default=None,
        description="With aid arms: SHA-256 of each arm's aid library at session start, by arm "
        "name. Null in a study without arms.",
    )
    worked_examples_sha256: str | None = Field(
        default=None,
        description="SHA-256 of the worked examples file at session start; null if the study "
        "has no worked examples.",
    )
    seed: int = Field(description="Seed that produced the selection.")
    demo_chosen: bool = Field(
        default=False,
        description="True if a demo visitor chose the condition (from `assign`). Such sessions "
        "are always excluded from analysis.",
    )
    cell: Cell = Field(description="Counterbalancing cell of the session.")
    selection: Selection = Field(description="The ids chosen for the session (no answer keys).")
    items: tuple[Item, ...] = Field(description="Frozen items used (answer keys included).")
    aids: tuple[Aid, ...] = Field(description="Frozen aids used.")
    worked_examples: tuple[WorkedExample, ...] = Field(
        default=(),
        description="Frozen worked examples shown in aided blocks (empty if the study has none).",
    )
    steps: tuple[Step, ...] = Field(description="The whole ordered step list, built once.")
    current: int = Field(ge=0, description="Index of the current step.")
    revision: int = Field(ge=0, description="Increases by one on every applied submit.")
    status: Status = Field(description="in_progress, complete or screened_out.")
    responses: tuple[Response, ...] = Field(description="Responses so far, in order.")
    comprehension_attempts: int = Field(default=0, description="Failed comprehension attempts.")
    practice_feedback: PracticeFeedback | None = Field(
        default=None, description="Feedback for the practice item answered by the last submit."
    )
    last_payload_sha256: str | None = Field(
        default=None,
        description="Hash of the last applied payload, to recognise a retried submit. A hash, "
        "not the payload, so discarded scratch text is not kept here.",
    )
    started_at: AwareDatetime = Field(description="When the session started (UTC).")
    step_shown_at: AwareDatetime = Field(description="When the current step was shown (UTC).")
    ended_at: AwareDatetime | None = Field(
        default=None, description="When the session ended: completed or screened out."
    )

    @property
    def mode(self) -> str:
        return self.config.mode

    @property
    def explain_mode(self) -> bool:
        return self.config.explain_mode

    @property
    def current_step(self) -> Step:
        return self.steps[self.current]

    def item(self, item_id: str) -> Item:
        for item in self.items:
            if item.item_id == item_id:
                return item
        raise StateError(f"item '{item_id}' is not in the frozen session")

    def aid(self, aid_id: str) -> Aid:
        for aid in self.aids:
            if aid.aid_id == aid_id:
                return aid
        raise StateError(f"aid '{aid_id}' is not in the frozen session")

    def worked_example(self, example_id: str) -> WorkedExample:
        for example in self.worked_examples:
            if example.example_id == example_id:
                return example
        raise StateError(f"worked example '{example_id}' is not in the frozen session")


# ---------------------------------------------------------------- starting a session


def _utc(now: datetime) -> datetime:
    if now.tzinfo is None or now.utcoffset() is None:
        raise StateError("timestamps must be timezone-aware")
    return now.astimezone(UTC)


def build_steps(
    config: StudyConfig,
    selection: Selection,
    worked_examples: tuple[WorkedExample, ...] = (),
) -> tuple[Step, ...]:
    """The ordered list of steps for one session. All flow decisions are made here.

    `worked_examples` are the frozen examples; an aided block gets the one of its task type."""
    example_for = {example.task_type: example.example_id for example in worked_examples}
    flow = config.flow
    steps: list[Step] = []
    if flow.consent:
        steps.append(Step(kind="consent"))
    steps.append(Step(kind="instructions"))
    for item_id in selection.practice_item_ids:
        steps.append(Step(kind="practice", item_id=item_id, is_practice=True))
    if flow.comprehension_check is not None:
        steps.append(Step(kind="comprehension"))

    per_item_aids = config.materials.aid_selection == "per_item"
    # Validation guarantees per_item aids use with_each_item, so they never get an aid step.
    display = config.materials.aid_display
    aid_step = display in ("before_block", "both")
    aid_on_items = display in ("with_each_item", "both")
    for b, block in enumerate(selection.blocks):
        common: dict[str, Any] = {"block_index": b, "aided": block.aided, "arm": block.arm}
        if block.aided and aid_step:
            steps.append(Step(kind="aid", aid_id=block.aid_ids[0], **common))
        if block.aided and flow.worked_example:
            # After the aid, before the items; only aided blocks, never scored.
            steps.append(Step(kind="example", example_id=example_for[block.task_type], **common))

        # Displayed items: scored items (each with its aid if aid_display says so) plus the
        # attention item, inserted before the scored item at its position (or last).
        shown: list[Step] = []
        for i, item_id in enumerate(block.item_ids):
            if not block.aided or not aid_on_items:
                aid_id = None
            elif per_item_aids:
                aid_id = block.aid_ids[i]  # this item's own aid
            else:
                aid_id = block.aid_ids[0]  # the block's aid, shown with each puzzle
            shown.append(Step(kind="item", item_id=item_id, aid_id=aid_id, **common))
        attention = selection.attention
        if attention is not None and attention.block_index == b:
            shown.insert(
                attention.position,
                Step(
                    kind="item",
                    item_id=attention.item_id,
                    # Same aid, shown the same way, as the block's scored items.
                    aid_id=attention.aid_id if aid_on_items else None,
                    is_attention=True,
                    **common,
                ),
            )
        steps.extend(shown)

        if flow.recall_question_per_block:
            steps.append(Step(kind="recall", **common))
        if flow.feedback_after_block:
            steps.append(Step(kind="feedback", **common))
    for name in flow.final_questions:
        steps.append(Step(kind="final", name=name))
    steps.append(Step(kind="complete"))
    return tuple(steps)


def _with_shown_options(item: Item, option_ids: tuple[str, ...]) -> Item:
    """The attention item with only the options that are shown, relabelled A, B, C, ... as
    for every item, and its answer moved to the new letter. Its prompt names the option by its
    text, never by its letter (validation checks this), so the instruction stays true."""
    kept = [o for o in item.options if o.id in option_ids]
    letters = string.ascii_uppercase
    options = tuple(Option(id=letters[i], text=o.text) for i, o in enumerate(kept))
    answer = next(n.id for n, o in zip(options, kept, strict=True) if o.id == item.answer)
    return item.model_copy(update={"options": options, "answer": answer})


def make_state(
    config: StudyConfig,
    cell: Cell,
    seed: int,
    *,
    root: str | Path,
    now: datetime,
    demo_chosen: bool = False,
    materials: StudyMaterials | None = None,
) -> SessionState:
    """Start a session: validate the study, select, resolve and freeze everything.

    `root` is the directory the config's material paths are relative to. Raises `StartError`
    if the study does not validate (this is the launch guard: a live study with fake
    materials is refused here), the cell is not one of the config's cells, or a selected id
    cannot be resolved.

    `materials` is the study's files already read and parsed (engine/study_materials.py); the
    API passes it so a start reads no file. Without it the files are read here. Either way the
    state, its frozen content and its hashes are identical.
    """
    now = _utc(now)
    root_dir = Path(root)
    if materials is None:
        try:
            materials = load_study_materials(config, root_dir)
        except MaterialsError:
            # Let the validation below name every problem (it reads the files itself).
            report = validate_loaded_study(config, (), root_dir, config.study_id)
            raise StartError("the study does not validate:\n" + "\n".join(report.errors)) from None
    report = validate_loaded_study(config, (), root_dir, config.study_id, materials)
    if not report.ok:
        raise StartError("the study does not validate:\n" + "\n".join(report.errors))
    if cell not in build_cells(config):
        raise StartError(f"cell {cell.id} is not one of the cells built from this config")

    # The files were read once, and each hash is of the bytes that were parsed, so the stored
    # hash always describes the frozen content.
    # One aid library, or one per arm.
    arm_aids: dict[str, tuple[Aid, ...]] = {}
    aids_list: list[Aid] = []
    for arm_name, (_digest, parsed) in materials.libraries.items():
        aids_list += parsed
        if arm_name is not None:
            arm_aids[arm_name] = parsed
    aids = tuple(aids_list)
    items = materials.items
    selection = select(config, cell, items, aids, seed, arm_aids=arm_aids or None)
    library_hashes = materials.library_hashes

    # Worked examples: one per task type, frozen for the aided blocks only.
    frozen_examples: tuple[WorkedExample, ...] = ()
    if config.flow.worked_example:
        assert materials.examples is not None  # validation guarantees it
        aided_types = {b.task_type for b in selection.blocks if b.aided}
        frozen_examples = tuple(e for e in materials.examples if e.task_type in aided_types)

    # Freeze exactly the items and aids the selection names, in selection order.
    items_by_id = {item.item_id: item for item in items}
    aids_by_id = {aid.aid_id: aid for aid in aids}
    item_ids = list(selection.practice_item_ids)
    aid_ids: list[str] = []
    for block in selection.blocks:
        item_ids += block.item_ids
        aid_ids += block.aid_ids
    if selection.attention is not None:
        item_ids.append(selection.attention.item_id)
        if selection.attention.aid_id is not None:
            aid_ids.append(selection.attention.aid_id)
    try:
        frozen_items = tuple(items_by_id[i] for i in item_ids)
        frozen_aids = tuple(aids_by_id[a] for a in dict.fromkeys(aid_ids))
    except KeyError as exc:
        raise StartError(f"selected id {exc} was not found in the materials") from exc

    if selection.attention is not None:
        frozen_items = tuple(
            _with_shown_options(item, selection.attention.option_ids)
            if item.item_id == selection.attention.item_id
            else item
            for item in frozen_items
        )

    # The hash is of the real config; the frozen copy keeps no participant allowlist, so a
    # session row never holds a list of recruited ids (the engine does not use it).
    frozen_participants = config.participants.model_copy(
        update={"allowlist": None, "allowlist_file": None}
    )
    return SessionState(
        config=config.model_copy(update={"participants": frozen_participants}),
        config_hash=config_hash(config),
        problems_sha256=materials.problems_sha256,
        aid_library_sha256=combined_aid_sha256(library_hashes),
        aid_library_sha256_by_arm=(
            {name: digest for name, digest in library_hashes.items() if name is not None}
            if config.arms is not None
            else None
        ),
        worked_examples_sha256=materials.examples_sha256,
        seed=seed,
        demo_chosen=demo_chosen,
        cell=cell,
        selection=selection,
        items=frozen_items,
        aids=frozen_aids,
        worked_examples=frozen_examples,
        steps=build_steps(config, selection, frozen_examples),
        current=0,
        revision=0,
        status="in_progress",
        responses=(),
        started_at=now,
        step_shown_at=now,
    )


# ---------------------------------------------------------------- payloads


class _Payload(FrozenModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class _Empty(_Payload):
    """Steps the participant only reads: the submit carries nothing."""


class _ConsentPayload(_Payload):
    consent: Literal[True]


class _ClientEvent(_Payload):
    kind: Literal["paste", "copy", "blur", "visibility"]
    # strict=False so an ISO string from JSON is accepted; AwareDatetime still refuses
    # a time without a timezone.
    at: AwareDatetime = Field(strict=False)


class _AnswerPayload(_Payload):
    option: str
    scratch: str | None = None
    events: list[_ClientEvent] = Field(default_factory=list)


class _ItemPayload(_AnswerPayload):
    # The honeypot is a hidden form field; practice items do not have it.
    honeypot: str | None = None


class _ComprehensionPayload(_Payload):
    # Only the chosen option per question. There is deliberately no "passed" field: the
    # server scores the answers (and extra="forbid" rejects a client-sent "passed").
    answers: dict[str, str]


class _TextPayload(_Payload):
    text: str = Field(max_length=MAX_TEXT_CHARS)


_PAYLOADS: dict[str, type[_Payload]] = {
    "consent": _ConsentPayload,
    "instructions": _Empty,
    "practice": _AnswerPayload,
    "comprehension": _ComprehensionPayload,
    "aid": _Empty,
    "example": _Empty,
    "item": _ItemPayload,
    "recall": _TextPayload,
    "feedback": _Empty,
    "final": _TextPayload,
}


def _parse_payload(kind: str, payload: Any) -> Any:
    if not isinstance(payload, dict):
        raise PayloadError("the payload must be a mapping")
    try:
        return _PAYLOADS[kind].model_validate(payload)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc']) or 'payload'}: {e['msg']}" for e in exc.errors()
        )
        raise PayloadError(f"invalid payload for a {kind} step: {problems}") from exc


def _payload_hash(payload: Any, pad: ScratchPad) -> str | None:
    """Hash of the payload, used to recognise a retried submit.

    Scratch text that is not going to be stored is left out first, so a hash of discarded
    text is not kept either (and a retry that differs only in discarded text still counts
    as a retry).
    """
    if isinstance(payload, dict) and not (pad.enabled and pad.record):
        payload = {k: v for k, v in payload.items() if k != "scratch"}
    try:
        # default=str: in-process callers may pass datetime objects (event times); a JSON
        # caller's strings hash the same way a second time, so a retry is still recognised.
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    except (TypeError, ValueError):
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- advancing


def advance(state: SessionState, payload: Any, *, revision: int, now: datetime) -> SessionState:
    """Apply the participant's submit for the current step and return the new state.

    `revision` is the revision the client saw. If it is the current revision the submit is
    applied. If it is one behind and the payload is identical to the one just applied, the
    state is returned unchanged (a retry). Anything else raises `StaleRevisionError`.
    """
    now = _utc(now)
    if isinstance(revision, bool) or not isinstance(revision, int):
        raise StateError("revision must be an integer")
    digest = _payload_hash(payload, state.config.flow.scratch_pad)
    if revision != state.revision:
        if (
            revision == state.revision - 1
            and digest is not None
            and digest == state.last_payload_sha256
        ):
            return state
        raise StaleRevisionError(
            f"revision {revision} is not current (the session is at revision {state.revision})"
        )
    if state.status != "in_progress":
        raise SessionClosedError(f"the session is {state.status}")

    step = state.current_step
    parsed = _parse_payload(step.kind, payload)
    elapsed_ms = int((now - state.step_shown_at).total_seconds() * 1000)
    clock_skew = elapsed_ms < 0
    response_ms = None if clock_skew else elapsed_ms
    response = Response(
        step_index=state.current,
        step_kind=step.kind,
        item_id=step.item_id,
        block_index=step.block_index,
        aided=step.aided,
        arm=step.arm if step.kind == "item" else None,
        aid_source=_aid_source(state, step),
        is_practice=step.is_practice,
        is_attention=step.is_attention,
        response_ms=response_ms,
        clock_skew=clock_skew,
        timestamp=now,
    )
    if step.block_index is not None and not step.is_attention:
        response = response.model_copy(
            update={"task_type": state.selection.blocks[step.block_index].task_type}
        )
    feedback: PracticeFeedback | None = None
    attempts = state.comprehension_attempts
    stay = False  # True: remain on this step (a failed comprehension attempt)
    status: Status = "in_progress"

    if step.kind in ("practice", "item"):
        response, feedback = _answer(state, step, parsed, response, response_ms)
    elif step.kind == "consent":
        response = response.model_copy(update={"value": "true"})
    elif step.kind == "comprehension":
        check = state.config.flow.comprehension_check
        assert check is not None  # the step only exists when the check is configured
        attempt = _score_comprehension(check, parsed.answers, state.comprehension_attempts + 1)
        passed = not attempt.wrong_question_ids
        response = response.model_copy(
            update={"value": "passed" if passed else "failed", "comprehension": attempt}
        )
        if not passed:
            attempts += 1
            if check.must_pass:
                stay = True
                if attempts >= check.max_attempts:
                    status = "screened_out"
    elif step.kind in ("recall", "final"):
        response = response.model_copy(update={"value": parsed.text})

    update: dict[str, Any] = {
        "responses": state.responses + (response,),
        "revision": state.revision + 1,
        "comprehension_attempts": attempts,
        "practice_feedback": feedback,
        "last_payload_sha256": digest,
        "step_shown_at": now,
        "status": status,
    }
    if status == "screened_out":
        update["ended_at"] = now
    if not stay:
        update["current"] = state.current + 1
        if state.steps[state.current + 1].kind == "complete":
            update["status"] = "complete"
            update["ended_at"] = now
    return state.model_copy(update=update)


def _score_comprehension(
    check: ComprehensionCheck, answers: dict[str, str], attempt_number: int
) -> ComprehensionAttempt:
    """Score one attempt against the config's answer keys. Malformed answers raise
    `PayloadError` and do not use up an attempt."""
    questions = {q.id: q for q in check.questions}
    if set(answers) != set(questions):
        raise PayloadError("answer every comprehension question exactly once")
    chosen: list[ComprehensionAnswer] = []
    wrong: list[str] = []
    for question in check.questions:  # config order, not the client's
        option = answers[question.id]
        if option not in {o.id for o in question.options}:
            raise PayloadError(f"option '{option}' is not an option of question '{question.id}'")
        chosen.append(ComprehensionAnswer(question_id=question.id, option_id=option))
        if option != question.answer:
            wrong.append(question.id)
    return ComprehensionAttempt(
        attempt=attempt_number, answers=tuple(chosen), wrong_question_ids=tuple(wrong)
    )


def _aid_source(state: SessionState, step: Step) -> AidSource:
    """Source of the aid the participant saw with this step; none if there was none.

    Under `before_block` the item steps carry no aid id, but the block's aid was shown just
    before them, so an item in an aided block still counts as aided by that aid.
    """
    aid_id = step.aid_id
    if aid_id is None and step.kind == "item" and step.aided and step.block_index is not None:
        if step.is_attention:
            assert state.selection.attention is not None
            aid_id = state.selection.attention.aid_id
        else:
            aid_id = state.selection.blocks[step.block_index].aid_ids[0]
    return state.aid(aid_id).source if aid_id else "none"


def _answer(
    state: SessionState,
    step: Step,
    parsed: Any,
    response: Response,
    response_ms: int | None,
) -> tuple[Response, PracticeFeedback | None]:
    """Handle a practice or item answer: check the option, score, keep or drop scratch text."""
    assert step.item_id is not None
    item = state.item(step.item_id)
    if parsed.option not in {option.id for option in item.options}:
        raise PayloadError(f"option '{parsed.option}' is not one of this item's options")
    if parsed.scratch is not None and len(parsed.scratch) > MAX_SCRATCH_CHARS:
        raise PayloadError(f"scratch pad text is longer than {MAX_SCRATCH_CHARS} characters")
    pad = state.config.flow.scratch_pad
    checks = state.config.checks
    kept = [e for e in parsed.events if e.kind in checks.log_events]
    honeypot = getattr(parsed, "honeypot", None)  # practice payloads have no such field
    update: dict[str, Any] = {
        "chosen_option": parsed.option,
        "scratch_text": parsed.scratch if pad.enabled and pad.record else None,
        "events": tuple(
            RecordedEvent(kind=e.kind, at=e.at.astimezone(UTC)) for e in kept[:MAX_EVENTS_PER_STEP]
        ),
        "events_dropped": max(0, len(kept) - MAX_EVENTS_PER_STEP),
        "honeypot": honeypot[:MAX_HONEYPOT_CHARS]
        if honeypot is not None and checks.honeypot_field
        else None,
    }
    feedback: PracticeFeedback | None = None
    try:
        if step.is_practice:
            feedback = practice_feedback(item, parsed.option)  # feedback only, no score
        elif not step.is_attention:
            update["correct"] = score(item, parsed.option, response_ms).correct
    except ScoringError as exc:  # cannot happen for a well-formed step list
        raise StateError(str(exc)) from exc
    return response.model_copy(update=update), feedback


# ---------------------------------------------------------------- what the client may see


class PublicOption(FrozenModel):
    id: str
    text: str


class PublicItem(FrozenModel):
    """An item as the participant sees it. There is deliberately no answer field, and no
    item id or task type either (the id or type of the attention item would give it away)."""

    prompt: str
    options: tuple[PublicOption, ...]
    aid_text: str | None = Field(
        default=None,
        description="The aid shown with this item, when aid_display attaches aids to items. "
        "Items of aided blocks, the attention item included; never practice or unaided items.",
    )
    aid_label: str | None = Field(
        default=None, description="Participant-facing label for the aid; set with aid_text."
    )


class PublicWorkedExample(FrozenModel):
    """A worked example as the participant sees it. Unlike a scored item it carries its
    answer (`correct_option`) on purpose: an example is teaching, not a test. Its puzzle is
    not a study puzzle, so this never reveals a scored item's key."""

    prompt: str
    options: tuple[PublicOption, ...]
    solution: str = Field(description="The step-by-step worked solution.")
    correct_option: str = Field(description="Id of the example puzzle's correct option.")


class PublicPracticeFeedback(FrozenModel):
    chosen_option: str
    correct_option: str
    was_correct: bool


class PublicProgress(FrozenModel):
    label: Literal["practice", "item"]
    current: int = Field(description="1-based position, as in 'item 2 of 6'.")
    total: int


class PublicComprehensionQuestion(FrozenModel):
    """A comprehension question as the participant sees it: no answer field."""

    id: str
    prompt: str
    options: tuple[PublicOption, ...]


class PublicScratchPad(FrozenModel):
    enabled: bool
    record: bool = Field(description="True if what is typed is stored.")


class PublicState(FrozenModel):
    kind: StepKind | Literal["screened_out"]
    revision: int = Field(description="Send this back with the next submit.")
    status: Status
    mode: Literal["demo", "live"]
    is_demo: bool
    explain_mode: bool
    title: str = Field(description="The neutral participant-facing study title.")
    text: str | None = Field(
        default=None,
        description="Participant-facing text of the step. On the instructions step: "
        "generated from the config, or the study's own text. Other text steps: the "
        "built-in text from engine/step_text.py, or the study's own text (flow.step_text).",
    )
    item: PublicItem | None = None
    worked_example: PublicWorkedExample | None = Field(
        default=None, description="The worked example, on example steps only."
    )
    aid_text: str | None = Field(default=None, description="Aid text on aid steps.")
    aid_label: str | None = Field(
        default=None, description="Participant-facing label for the aid; set with aid_text."
    )
    question_name: str | None = Field(default=None, description="Name of a final question.")
    scratch_pad: PublicScratchPad | None = None
    log_events: tuple[Literal["paste", "copy", "blur", "visibility"], ...] | None = Field(
        default=None,
        description="On practice and item steps: the browser events the study records. The "
        "client sends only these (the server drops the rest anyway).",
    )
    honeypot_field: bool | None = Field(
        default=None,
        description="On practice and item steps: whether the page carries the hidden honeypot "
        "field (item submits send it as `honeypot`; practice submits never do).",
    )
    progress: PublicProgress | None = None
    practice_feedback: PublicPracticeFeedback | None = None
    comprehension_attempts_left: int | None = None
    comprehension_questions: tuple[PublicComprehensionQuestion, ...] | None = None
    comprehension_failed: bool | None = Field(
        default=None,
        description="True after a failed attempt: not all answers were correct (says nothing "
        "about which).",
    )
    comprehension_wrong_question_ids: tuple[str, ...] | None = Field(
        default=None,
        description="After a failed attempt, only when show_wrong_questions is true: which "
        "questions were wrong (never the right answers).",
    )


def _progress(state: SessionState) -> PublicProgress | None:
    kind = state.current_step.kind
    if kind not in ("practice", "item"):
        return None
    # Positions of this kind of step in the list. The attention item counts like any other
    # item so it does not stand out.
    positions = [i for i, s in enumerate(state.steps) if s.kind == kind]
    label: Literal["practice", "item"] = "practice" if kind == "practice" else "item"
    return PublicProgress(
        label=label, current=positions.index(state.current) + 1, total=len(positions)
    )


def _aid_label(state: SessionState, arm: str | None) -> str:
    """The label shown with an aid: the arm's own label if it has one, else the shared one."""
    config = state.config
    if config.arms is not None and arm is not None and arm != NO_AID:
        return config.arms.arm(arm).label or config.materials.aid_label
    return config.materials.aid_label


def public_state(state: SessionState) -> PublicState:
    """The client's view of the current step. Built field by field from public models."""
    step = state.current_step
    config = state.config
    kind: StepKind | Literal["screened_out"] = step.kind
    if state.status == "screened_out":
        kind = "screened_out"
    fields: dict[str, Any] = {
        "kind": kind,
        "revision": state.revision,
        "status": state.status,
        "mode": config.mode,
        "is_demo": config.mode == "demo",
        "explain_mode": config.explain_mode,
        "title": config.participant_title,
    }
    if kind == "instructions":
        fields["text"] = build_instructions(config, aided=bool(state.cell.aided))
    elif kind == "consent":
        fields["text"] = consent_text(config)
    elif kind == "comprehension":
        fields["text"] = comprehension_text(config)
    elif kind == "recall":
        fields["text"] = recall_text(config)
    elif kind == "feedback":
        fields["text"] = feedback_text(config)
    elif kind == "final":
        fields["text"] = final_text(config, step.name)
    elif kind == "complete":
        fields["text"] = complete_text(config)
    elif kind == "screened_out":
        fields["text"] = screened_out_text(config)
    if step.kind in ("practice", "item") and kind == step.kind:
        assert step.item_id is not None
        item = state.item(step.item_id)
        aid_text = state.aid(step.aid_id).text if step.aid_id else None
        fields["item"] = PublicItem(
            prompt=item.prompt,
            options=tuple(PublicOption(id=o.id, text=o.text) for o in item.options),
            aid_text=aid_text,
            aid_label=_aid_label(state, step.arm) if aid_text is not None else None,
        )
        fields["scratch_pad"] = PublicScratchPad(
            enabled=config.flow.scratch_pad.enabled,
            record=config.flow.scratch_pad.enabled and config.flow.scratch_pad.record,
        )
        fields["log_events"] = config.checks.log_events
        fields["honeypot_field"] = config.checks.honeypot_field
        fields["progress"] = _progress(state)
    if step.kind == "aid" and step.aid_id:
        fields["aid_text"] = state.aid(step.aid_id).text
        fields["aid_label"] = _aid_label(state, step.arm)
    if step.kind == "example" and kind == "example":
        assert step.example_id is not None
        example = state.worked_example(step.example_id)
        fields["worked_example"] = PublicWorkedExample(
            prompt=example.puzzle.prompt,
            options=tuple(PublicOption(id=o.id, text=o.text) for o in example.puzzle.options),
            solution=example.solution,
            correct_option=example.puzzle.answer,
        )
    if step.kind == "final":
        fields["question_name"] = step.name
    if state.practice_feedback is not None:
        fb = state.practice_feedback
        fields["practice_feedback"] = PublicPracticeFeedback(
            chosen_option=fb.chosen_option,
            correct_option=fb.correct_option,
            was_correct=fb.was_correct,
        )
    check = config.flow.comprehension_check
    if step.kind == "comprehension" and kind == "comprehension" and check is not None:
        fields["comprehension_attempts_left"] = check.max_attempts - state.comprehension_attempts
        fields["comprehension_questions"] = tuple(
            PublicComprehensionQuestion(
                id=q.id,
                prompt=q.prompt,
                options=tuple(PublicOption(id=o.id, text=o.text) for o in q.options),
            )
            for q in check.questions
        )
        last = state.responses[-1] if state.responses else None
        shown = check.show_wrong_questions
        failed = last is not None and last.comprehension is not None
        fields["comprehension_failed"] = failed or None
        if failed and shown:  # a failed attempt just made
            fields["comprehension_wrong_question_ids"] = last.comprehension.wrong_question_ids
    return PublicState(**fields)
