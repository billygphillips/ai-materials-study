"""Tests for engine/state.py."""

import hashlib
import json
import shutil
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from engine.config import StudyConfig, load_config
from engine.design import Cell, build_cells
from engine.state import (
    MAX_SCRATCH_CHARS,
    PayloadError,
    SessionClosedError,
    SessionState,
    StaleRevisionError,
    StartError,
    advance,
    make_state,
    public_state,
)

ROOT = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
ANSWER_KEYS = {"answer", "correct", "is_correct"}


def load(name: str) -> tuple[StudyConfig, tuple[Cell, ...]]:
    config, _ = load_config(ROOT / "config" / f"{name}.yaml")
    return config, build_cells(config)


def with_flow(config: StudyConfig, **updates: object) -> StudyConfig:
    return config.model_copy(update={"flow": {**config.flow.model_dump(), **updates}})


def start(config: StudyConfig, cell: Cell, seed: int = 1, root: Path = ROOT) -> SessionState:
    return make_state(config, cell, seed, root=root, now=T0)


def comprehension_answers(state: SessionState, *, correct: bool = True) -> dict:
    """A comprehension payload: every answer right, or (correct=False) the first one wrong."""
    check = state.config.flow.comprehension_check
    answers = {q.id: q.answer for q in check.questions}
    if not correct:
        first = check.questions[0]
        answers[first.id] = next(o.id for o in first.options if o.id != first.answer)
    return {"answers": answers}


def payload_for(state: SessionState, *, correct: bool = True) -> dict:
    """A valid submit for the current step; for items, the correct (or a wrong) option."""
    step = state.current_step
    if step.kind in ("practice", "item"):
        item = state.item(step.item_id)
        wrong = next(o.id for o in item.options if o.id != item.answer)
        return {"option": item.answer if correct else wrong}
    return {
        "consent": {"consent": True},
        "comprehension": comprehension_answers(state),
        "recall": {"text": "some recall"},
        "final": {"text": "no"},
    }.get(step.kind, {})


def walk(state: SessionState, *, correct: bool = True) -> tuple[SessionState, list]:
    """Answer every step until the session ends; also returns every public state seen."""
    seen = [public_state(state)]
    clock = T0
    while state.status == "in_progress":
        clock += timedelta(seconds=5)
        state = advance(
            state, payload_for(state, correct=correct), revision=state.revision, now=clock
        )
        seen.append(public_state(state))
    return state, seen


def with_materials(config: StudyConfig, **updates: object) -> StudyConfig:
    return config.model_copy(update={"materials": {**config.materials.model_dump(), **updates}})


def check_aid_fields(config: StudyConfig, state: SessionState, seen: list) -> None:
    """Leak scan for a finished session: `seen[i]` is the public state of `state.steps[i]`.

    Public states use only aid_text / aid_label (never the old per-demo names), aid text
    appears only where the config says, and never on practice or unaided items.
    The attention item of an aided block carries the block's, like its scored items.
    """
    assert len(seen) == len(state.steps)
    texts = {a.aid_id: a.text for a in state.aids}
    label = config.materials.aid_label
    for step, public in zip(state.steps, seen, strict=True):
        dumped = public.model_dump_json()
        assert "strategy_text" not in dumped and "hint_text" not in dumped
        if step.kind in ("practice", "item"):
            item = public.item
            assert (item.aid_text is None) == (item.aid_label is None)
            plain = step.is_practice or not step.aided
            if plain or step.aid_id is None:
                assert item.aid_text is None and item.aid_label is None
            else:
                assert item.aid_text == texts[step.aid_id] and item.aid_label == label
            assert public.aid_text is None
        elif step.kind == "aid":
            assert public.aid_text == texts[step.aid_id] and public.aid_label == label
            assert public.item is None
        else:
            assert public.aid_text is None and public.aid_label is None and public.item is None
    # an aid text never appears in a public state that is not allowed to carry one
    for step, public in zip(state.steps, seen, strict=True):
        if step.kind not in ("aid", "item") or not step.aided:
            assert not any(t in public.model_dump_json() for t in texts.values())


def keys_in(value: object) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in keys_in(v)}
    if isinstance(value, list):
        return {k for v in value for k in keys_in(v)}
    return set()


# ---------------------------------------------------------------- starting


def test_same_config_cell_seed_gives_identical_state() -> None:
    config, cells = load("strategy_demo")
    assert start(config, cells[3], 9) == start(config, cells[3], 9)
    assert start(config, cells[3], 9) != start(config, cells[3], 10)


def test_state_freezes_hashes_selection_and_answer_keys() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 5)
    assert (
        state.problems_sha256
        == hashlib.sha256((ROOT / config.materials.problems).read_bytes()).hexdigest()
    )
    assert (
        state.aid_library_sha256
        == hashlib.sha256((ROOT / config.materials.aid_library).read_bytes()).hexdigest()
    )
    assert state.mode == "demo" and state.explain_mode is True
    assert state.started_at.utcoffset() == timedelta(0)
    wanted = {i for b in state.selection.blocks for i in b.item_ids}
    wanted |= set(state.selection.practice_item_ids)
    wanted.add(state.selection.attention.item_id)
    assert {i.item_id for i in state.items} == wanted
    assert all(i.answer for i in state.items)


def test_pinned_selection_and_state_summary() -> None:
    """Fails if a Python or library upgrade changes seeded selection or the step list."""
    config, cells = load("strategy_demo")
    state = start(config, cells[6], 1234)
    assert state.cell.id == "c07"
    assert json.loads(state.selection.model_dump_json()) == {
        "cell_id": "c07",
        "seed": 1234,
        "practice_item_ids": ["tc-p1", "sw-p1", "od-p1"],
        "blocks": [
            {
                "task_type": "swap_tracking",
                "aided": False,
                "item_ids": ["sw-07", "sw-05"],
                "aid_ids": [],
                "arm": None,
            },
            {
                "task_type": "order_deduction",
                "aided": False,
                "item_ids": ["od-09", "od-08"],
                "aid_ids": [],
                "arm": None,
            },
            {
                "task_type": "truth_chain",
                "aided": True,
                "item_ids": ["tc-03", "tc-09"],
                "aid_ids": ["strat-tc-02"],
                "arm": None,
            },
        ],
        "attention": {
            "item_id": "attn-01",
            "block_index": 1,
            "position": 2,
            "option_ids": ["A", "B", "C", "D"],
            "aid_id": None,
        },
    }
    summary = [(s.kind, s.item_id or s.aid_id or s.example_id or s.name) for s in state.steps]
    assert summary == [
        ("consent", None),
        ("instructions", None),
        ("practice", "tc-p1"),
        ("practice", "sw-p1"),
        ("practice", "od-p1"),
        ("comprehension", None),
        ("item", "sw-07"),
        ("item", "sw-05"),
        ("recall", None),
        ("feedback", None),
        ("item", "od-09"),
        ("item", "od-08"),
        ("item", "attn-01"),
        ("recall", None),
        ("feedback", None),
        ("aid", "strat-tc-02"),
        ("example", "tc-ex"),
        ("item", "tc-03"),
        ("item", "tc-09"),
        ("recall", None),
        ("feedback", None),
        ("final", "used_outside_help"),
        ("complete", None),
    ]


def test_live_config_with_fake_materials_is_refused() -> None:
    config, cells = load("strategy_demo")
    live = config.model_copy(update={"mode": "live"})
    with pytest.raises(StartError, match="launch guard"):
        start(live, cells[0])


def test_cell_from_another_config_is_refused() -> None:
    config, _ = load("strategy_demo")
    _, hint_cells = load("hints_demo")
    with pytest.raises(StartError, match="cell"):
        start(config, hint_cells[0])


def test_naive_timestamp_is_refused() -> None:
    config, cells = load("strategy_demo")
    with pytest.raises(ValueError, match="timezone"):
        make_state(config, cells[0], 1, root=ROOT, now=datetime(2026, 1, 1))


def test_items_are_frozen_so_later_file_changes_do_not_matter(tmp_path: Path) -> None:
    config, cells = load("strategy_demo")
    for rel in (
        config.materials.problems,
        config.materials.aid_library,
        config.materials.worked_examples,
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    state = start(config, cells[0], 3, root=tmp_path)
    (tmp_path / config.materials.problems).write_text("items: []\n")  # file changes afterwards
    final, _ = walk(state)
    assert final.status == "complete"
    assert sum(r.correct is True for r in final.responses) == 6


# ---------------------------------------------------------------- full sessions


@pytest.mark.parametrize("index", range(18))
def test_full_strategy_demo_session_for_every_cell(index: int) -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[index], 100 + index)
    state, seen = walk(state)
    assert state.status == "complete" and state.current_step.kind == "complete"
    scored = [r for r in state.responses if r.correct is not None]
    assert len(scored) == 6 and all(r.correct for r in scored)  # 3 blocks x 2 items
    assert len([r for r in state.responses if r.is_practice]) == 3  # one per task type
    assert len([r for r in state.responses if r.is_attention]) == 1
    assert sum(1 for s in state.steps if s.kind == "aid") == len(state.cell.aided)
    check_aid_fields(config, state, seen)
    comprehension = [r for r in state.responses if r.step_kind == "comprehension"]
    assert len(comprehension) == 1 and comprehension[0].correct is None  # not a scored item
    assert comprehension[0].comprehension.wrong_question_ids == ()
    # No public state at any step may carry an answer key.
    for public in seen:
        dumped = json.loads(public.model_dump_json())
        # practice feedback and the worked example show an answer on purpose (see
        # test_worked_example_step_is_public_and_leaks_no_scored_key for the example).
        skip = {"practice_feedback", "worked_example"}
        banned = keys_in({k: v for k, v in dumped.items() if k not in skip}) & (
            ANSWER_KEYS | {"correct_option", "was_correct"}
        )
        assert banned == set(), (public.kind, banned)


@pytest.mark.parametrize("condition", ["hint", "no_hint"])
def test_full_hints_demo_session(condition: str) -> None:
    config, cells = load("hints_demo")
    cell = next(c for c in cells if c.condition == condition)
    state, seen = walk(start(config, cell, 7))
    assert state.status == "complete"
    scored = [r for r in state.responses if r.correct is not None]
    assert len(scored) == 8
    hints_shown = [p.item.aid_text for p in seen if p.item and p.kind == "item"]
    if condition == "hint":
        # every item has its hint, the attention item included
        assert sum(h is not None for h in hints_shown) == 9
        assert sum(h is None for h in hints_shown) == 0
    else:
        assert all(h is None for h in hints_shown)
    assert not any(p.kind == "aid" for p in seen)  # hints come with the item, no aid step
    check_aid_fields(config, state, seen)


def test_public_state_for_attention_item_looks_like_any_item() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    shapes = set()
    while state.status == "in_progress":
        if state.current_step.kind == "item":
            shapes.add(tuple(sorted(json.loads(public_state(state).model_dump_json()))))
        state = advance(state, payload_for(state), revision=state.revision, now=T0)
    assert len(shapes) == 1


def test_public_json_never_contains_the_frozen_answer_text_keys() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[1], 2)
    dumped = public_state(state).model_dump_json()
    assert '"answer"' not in dumped
    state = advance(state, {"consent": True}, revision=0, now=T0)
    state = advance(state, {}, revision=1, now=T0)
    assert public_state(state).item is not None  # practice item
    assert '"answer"' not in public_state(state).model_dump_json()


def test_progress_labels_and_counts() -> None:
    config, cells = load("strategy_demo")
    _, seen = walk(start(config, cells[0], 4))
    practice = [p.progress for p in seen if p.kind == "practice"]
    assert [(p.label, p.current, p.total) for p in practice] == [
        ("practice", 1, 3),
        ("practice", 2, 3),
        ("practice", 3, 3),
    ]
    items = [p.progress for p in seen if p.kind == "item"]
    assert [p.current for p in items] == [1, 2, 3, 4, 5, 6, 7]  # 6 scored + attention
    assert {p.total for p in items} == {7}


# ---------------------------------------------------------------- practice


def test_practice_is_recorded_unscored_and_feedback_is_shown_once() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    state = advance(state, {"consent": True}, revision=0, now=T0)
    state = advance(state, {}, revision=1, now=T0)
    assert state.current_step.kind == "practice"
    item = state.item(state.current_step.item_id)
    wrong = next(o.id for o in item.options if o.id != item.answer)
    state = advance(state, {"option": wrong}, revision=2, now=T0 + timedelta(seconds=7))
    response = state.responses[-1]
    assert response.is_practice and response.correct is None and response.chosen_option == wrong
    assert response.response_ms == 7000
    feedback = public_state(state).practice_feedback
    assert feedback is not None
    assert (feedback.chosen_option, feedback.correct_option, feedback.was_correct) == (
        wrong,
        item.answer,
        False,
    )
    assert state.current_step.kind == "practice"  # the next of three practice items
    state = advance(state, payload_for(state), revision=3, now=T0)
    assert public_state(state).practice_feedback.was_correct is True  # about the new answer
    state = advance(state, payload_for(state), revision=4, now=T0)
    state = advance(state, comprehension_answers(state), revision=5, now=T0)
    assert public_state(state).practice_feedback is None  # only right after the answer


def test_practice_items_zero_skips_the_phase() -> None:
    config, cells = load("strategy_demo")
    config = config.model_copy(update={"practice_items": 0})
    state = start(config, cells[0], 4)
    assert "practice" not in {s.kind for s in state.steps}
    state, seen = walk(state)
    assert state.status == "complete"
    assert not any(r.is_practice for r in state.responses)


def test_practice_and_attention_answers_are_never_scored_even_when_wrong() -> None:
    config, cells = load("strategy_demo")
    state, _ = walk(start(config, cells[0], 4), correct=False)
    scored = [r for r in state.responses if r.correct is not None]
    assert len(scored) == 6 and not any(r.correct for r in scored)
    assert all(r.correct is None for r in state.responses if r.is_practice or r.is_attention)


def test_attention_response_has_no_task_type_but_other_items_do() -> None:
    config, cells = load("strategy_demo")
    state, _ = walk(start(config, cells[0], 4), correct=True)
    for r in state.responses:
        if r.is_attention:
            assert r.task_type is None
        elif r.step_kind == "item":
            assert r.task_type is not None


# ---------------------------------------------------------------- comprehension


def to_comprehension(config: StudyConfig, cell: Cell) -> SessionState:
    state = start(config, cell, 4)
    rev = 0
    while state.current_step.kind != "comprehension":
        state = advance(state, payload_for(state), revision=rev, now=T0)
        rev += 1
    return state


def fail(state: SessionState, now: datetime = T0) -> SessionState:
    return advance(
        state, comprehension_answers(state, correct=False), revision=state.revision, now=now
    )


def test_comprehension_all_correct_passes() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    state = advance(state, comprehension_answers(state), revision=state.revision, now=T0)
    assert state.status == "in_progress" and state.current_step.kind in ("aid", "item")
    last = state.responses[-1]
    assert last.value == "passed" and last.correct is None
    assert last.comprehension.attempt == 1 and last.comprehension.wrong_question_ids == ()
    assert state.comprehension_attempts == 0


def test_comprehension_one_wrong_fails_and_is_retried() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    assert public_state(state).comprehension_attempts_left == 2
    state = fail(state)
    assert state.status == "in_progress" and state.current_step.kind == "comprehension"
    attempt = state.responses[-1].comprehension
    assert attempt.attempt == 1 and attempt.wrong_question_ids == ("q1",)
    assert {a.question_id for a in attempt.answers} == {"q1", "q2"}
    pub = public_state(state)
    assert pub.comprehension_attempts_left == 1
    assert pub.comprehension_failed is True and pub.comprehension_wrong_question_ids is None
    state = advance(state, comprehension_answers(state), revision=state.revision, now=T0)
    assert state.current_step.kind in ("aid", "item")
    assert state.responses[-1].comprehension.attempt == 2


def test_comprehension_failure_after_max_attempts_screens_out() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    for attempt in range(1, 3):
        state = fail(state)
        if attempt < 2:
            assert state.status == "in_progress"
            assert public_state(state).comprehension_attempts_left == 2 - attempt
    assert state.status == "screened_out"
    assert public_state(state).kind == "screened_out"
    assert [r.value for r in state.responses[-2:]] == ["failed"] * 2
    assert [r.comprehension.attempt for r in state.responses[-2:]] == [1, 2]
    with pytest.raises(SessionClosedError):
        advance(state, comprehension_answers(state), revision=state.revision, now=T0)


def test_comprehension_not_required_lets_a_failed_participant_continue() -> None:
    config, cells = load("strategy_demo")
    check = config.flow.comprehension_check.model_dump() | {"must_pass": False, "max_attempts": 1}
    state = to_comprehension(with_flow(config, comprehension_check=check), cells[0])
    state = fail(state)
    assert state.status == "in_progress" and state.current_step.kind in ("aid", "item")
    assert state.responses[-1].value == "failed"


def test_client_sent_passed_flag_is_rejected() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    for bad in (
        {"passed": True},
        {**comprehension_answers(state, correct=False), "passed": True},
    ):
        with pytest.raises(PayloadError):
            advance(state, bad, revision=state.revision, now=T0)


def test_malformed_comprehension_answers_are_rejected_and_cost_no_attempt() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    good = comprehension_answers(state)["answers"]
    for bad in (
        {"answers": {"q1": good["q1"]}},  # missing q2
        {"answers": {**good, "q3": "A"}},  # unknown question
        {"answers": {**good, "q1": "Z"}},  # not an option
        {"answers": {**good, "q1": 1}},  # not a string
        {"answers": ["A", "B"]},
        {},
    ):
        with pytest.raises(PayloadError):
            advance(state, bad, revision=state.revision, now=T0)
    assert state.comprehension_attempts == 0 and len(state.responses) == 5


def test_comprehension_public_state_has_questions_but_no_answers() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    check = config.flow.comprehension_check
    states = [public_state(state), public_state(fail(state))]
    for pub in states:
        assert [q.id for q in pub.comprehension_questions] == [q.id for q in check.questions]
        assert pub.comprehension_questions[0].options[0].text
        data = json.loads(pub.model_dump_json())
        assert not keys_in(data) & ANSWER_KEYS
    # the right answer of the question that was wrong is not revealed by the failed state
    failed = json.loads(states[1].model_dump_json())
    assert failed["comprehension_failed"] is True
    assert failed["comprehension_wrong_question_ids"] is None  # hidden by default
    assert failed["comprehension_questions"][0].keys() == {"id", "prompt", "options"}
    # the walk's states never show it either
    _, seen = walk(start(config, cells[0], 4))
    assert all(not keys_in(json.loads(p.model_dump_json())) & ANSWER_KEYS for p in seen)
    assert any(p.comprehension_questions for p in seen)


def test_show_wrong_questions_defaults_to_hidden_and_can_be_switched_on() -> None:
    config, cells = load("strategy_demo")
    check = config.flow.comprehension_check
    assert check.show_wrong_questions is False and check.max_attempts == 2
    assert all(len(q.options) == 4 for q in check.questions)
    hidden = fail(to_comprehension(config, cells[0]))
    pub = public_state(hidden)
    assert pub.comprehension_failed is True and pub.comprehension_wrong_question_ids is None
    assert pub.comprehension_attempts_left == 1
    assert json.loads(pub.model_dump_json())["comprehension_wrong_question_ids"] is None
    assert hidden.responses[-1].comprehension.wrong_question_ids == ("q1",)  # still recorded
    shown_config = with_flow(
        config, comprehension_check={**check.model_dump(), "show_wrong_questions": True}
    )
    shown = public_state(fail(to_comprehension(shown_config, cells[0])))
    assert shown.comprehension_wrong_question_ids == ("q1",)
    for pub in (public_state(hidden), shown):
        assert not keys_in(json.loads(pub.model_dump_json())) & ANSWER_KEYS
        assert '"answer"' not in pub.model_dump_json()
    # a state before any failed attempt carries neither field
    first = public_state(to_comprehension(shown_config, cells[0]))
    assert first.comprehension_failed is None and first.comprehension_wrong_question_ids is None


def test_no_comprehension_step_when_not_configured() -> None:
    config, cells = load("strategy_demo")
    state = start(with_flow(config, comprehension_check=None), cells[0], 4)
    assert "comprehension" not in {s.kind for s in state.steps}


# ---------------------------------------------------------------- revisions and payloads


def test_stale_and_future_revisions_are_rejected() -> None:
    config, cells = load("strategy_demo")
    s0 = start(config, cells[0], 4)
    s1 = advance(s0, {"consent": True}, revision=0, now=T0)
    s2 = advance(s1, {}, revision=1, now=T0)
    with pytest.raises(StaleRevisionError):
        advance(s2, {}, revision=0, now=T0)  # two behind
    with pytest.raises(StaleRevisionError):
        advance(s1, {}, revision=5, now=T0)  # from the future
    assert s1.revision == 1 and s2.revision == 2


def test_retried_identical_submit_is_idempotent() -> None:
    config, cells = load("strategy_demo")
    s0 = start(config, cells[0], 4)
    s1 = advance(s0, {"consent": True}, revision=0, now=T0)
    again = advance(s1, {"consent": True}, revision=0, now=T0 + timedelta(seconds=1))
    assert again == s1 and len(again.responses) == 1
    # Same revision, different payload: not a retry of what was applied.
    with pytest.raises(StaleRevisionError):
        advance(s1, {"consent": True, "x": 1}, revision=0, now=T0)


def test_retried_final_submit_on_a_completed_session_is_idempotent() -> None:
    config, cells = load("strategy_demo")
    state, _ = walk(start(config, cells[0], 4))
    last = state.responses[-1]
    payload = {"text": last.value}
    assert advance(state, payload, revision=state.revision - 1, now=T0) == state


def test_payload_validation_per_step() -> None:
    config, cells = load("strategy_demo")
    s0 = start(config, cells[0], 4)
    for bad in ({"consent": False}, {}, {"consent": "yes"}, "x", None):
        with pytest.raises(PayloadError):
            advance(s0, bad, revision=0, now=T0)
    s = advance(s0, {"consent": True}, revision=0, now=T0)
    with pytest.raises(PayloadError):
        advance(s, {"unexpected": 1}, revision=1, now=T0)
    s = advance(s, {}, revision=1, now=T0)  # practice step now
    with pytest.raises(PayloadError, match="options"):
        advance(s, {"option": "Z"}, revision=2, now=T0)
    with pytest.raises(PayloadError):
        advance(s, {}, revision=2, now=T0)
    assert s.revision == 2  # failed submits change nothing


def test_recall_text_is_capped() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    while state.current_step.kind != "recall":
        state = advance(state, payload_for(state), revision=state.revision, now=T0)
    with pytest.raises(PayloadError):
        advance(state, {"text": "x" * 1001}, revision=state.revision, now=T0)


# ---------------------------------------------------------------- scratch pad


def first_item_state(config: StudyConfig, cell: Cell) -> SessionState:
    state = start(config, cell, 4)
    while state.current_step.kind != "item":
        state = advance(state, payload_for(state), revision=state.revision, now=T0)
    return state


def test_scratch_text_stored_when_recording_and_never_scored() -> None:
    config, cells = load("strategy_demo")  # record: true
    state = first_item_state(config, cells[0])
    item = state.item(state.current_step.item_id)
    other = next(o.id for o in item.options if o.id != item.answer)
    with_text = advance(
        state, {"option": other, "scratch": "my working"}, revision=state.revision, now=T0
    )
    without = advance(state, {"option": other}, revision=state.revision, now=T0)
    assert with_text.responses[-1].scratch_text == "my working"
    assert with_text.responses[-1].correct is False
    assert with_text.responses[-1].correct == without.responses[-1].correct
    assert "my working" not in public_state(with_text).model_dump_json()


def test_scratch_text_discarded_when_not_recording_or_disabled() -> None:
    config, cells = load("hints_demo")  # record: false
    cell = cells[0]
    state = first_item_state(config, cell)
    out = advance(state, {"option": "A", "scratch": "private"}, revision=state.revision, now=T0)
    assert out.responses[-1].scratch_text is None
    assert "private" not in out.model_dump_json()  # not kept anywhere in the state
    off = with_flow(config, scratch_pad={"enabled": False, "record": True})
    state = first_item_state(off, cell)
    out = advance(state, {"option": "A", "scratch": "private"}, revision=state.revision, now=T0)
    assert out.responses[-1].scratch_text is None
    assert public_state(state).scratch_pad.enabled is False


def test_scratch_text_cap_is_a_clear_error_and_the_cap_itself_is_accepted() -> None:
    config, cells = load("strategy_demo")
    state = first_item_state(config, cells[0])
    ok = advance(
        state, {"option": "A", "scratch": "x" * MAX_SCRATCH_CHARS}, revision=state.revision, now=T0
    )
    assert len(ok.responses[-1].scratch_text) == MAX_SCRATCH_CHARS
    with pytest.raises(PayloadError, match="5000"):
        advance(
            state,
            {"option": "A", "scratch": "x" * (MAX_SCRATCH_CHARS + 1)},
            revision=state.revision,
            now=T0,
        )


def test_scratch_text_of_one_session_is_not_in_another_sessions_public_state() -> None:
    config, cells = load("strategy_demo")
    a = first_item_state(config, cells[0])
    b = first_item_state(config, cells[0])
    a = advance(a, {"option": "A", "scratch": "secret-working"}, revision=a.revision, now=T0)
    for public in (public_state(b), public_state(a)):
        assert "secret-working" not in public.model_dump_json()


# ---------------------------------------------------------------- time


def test_timestamps_are_utc_and_response_time_uses_server_clock() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    plus_two = timezone(timedelta(hours=2))
    now = (T0 + timedelta(milliseconds=2500)).astimezone(plus_two)
    state = advance(state, {"consent": True}, revision=0, now=now)
    assert state.responses[0].response_ms == 2500
    assert state.responses[0].timestamp.utcoffset() == timedelta(0)
    with pytest.raises(ValueError, match="timezone"):
        advance(state, {}, revision=1, now=datetime(2026, 1, 1))


# ---------------------------------------------------------------- strategy box, clock, end time


def test_aided_items_show_the_blocks_strategy_and_unaided_items_do_not() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    _, seen = walk(state)
    aided_blocks = {s.block_index for s in state.steps if s.aided}
    shown = []
    while state.status == "in_progress":
        step = state.current_step
        if step.kind == "item":
            item = public_state(state).item
            shown.append((step, item))
        state = advance(state, payload_for(state), revision=state.revision, now=T0)
    assert any(s.block_index in aided_blocks for s, _ in shown)
    strategies = {a.aid_id: a.text for a in state.aids}
    for step, item in shown:
        if not step.aided:
            assert item.aid_text is None
        else:  # the attention item of an aided block shows the block's strategy too
            assert item.aid_text == strategies[step.aid_id]
    # the aid step still shows it, and no public state anywhere carries an answer key
    assert any(p.kind == "aid" and p.aid_text for p in seen)
    for p in seen:
        assert '"answer"' not in p.model_dump_json()


def test_hints_demo_items_carry_aid_text_and_label() -> None:
    config, cells = load("hints_demo")
    cell = next(c for c in cells if c.condition == "hint")
    state, seen = walk(start(config, cell, 7))
    items = [p.item for p in seen if p.kind == "item"]
    assert sum(i.aid_text is not None for i in items) == 9
    assert all(i.aid_label == config.materials.aid_label for i in items if i.aid_text)
    check_aid_fields(config, state, seen)


@pytest.mark.parametrize(
    ("display", "aid_steps", "aided_items_with_text"),
    [("before_block", 1, 0), ("with_each_item", 0, 2), ("both", 1, 2)],
)
def test_each_aid_display_gives_the_expected_steps_and_item_aid_text(
    display: str, aid_steps: int, aided_items_with_text: int
) -> None:
    config, cells = load("strategy_demo")
    config = with_materials(config, aid_display=display)
    cell = next(c for c in cells if len(c.aided) == 1)
    state, seen = walk(start(config, cell, 5))
    assert sum(s.kind == "aid" for s in state.steps) == aid_steps
    aided_scored = [
        p
        for s, p in zip(state.steps, seen, strict=True)
        if s.kind == "item" and s.aided and not s.is_attention
    ]
    assert len(aided_scored) == 2
    assert sum(p.item.aid_text is not None for p in aided_scored) == aided_items_with_text
    check_aid_fields(config, state, seen)
    assert all(not keys_in(json.loads(p.model_dump_json())) & ANSWER_KEYS for p in seen)


def test_per_item_aids_with_before_block_are_refused_when_the_config_is_built() -> None:
    config, cells = load("hints_demo")
    with pytest.raises(ValueError, match="per_item needs aid_display with_each_item"):
        with_materials(config, aid_display="before_block")


def test_clock_going_backwards_gives_null_time_and_a_flag() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    state = advance(state, {"consent": True}, revision=0, now=T0 - timedelta(seconds=3))
    r = state.responses[0]
    assert r.response_ms is None and r.clock_skew is True
    state = advance(state, {}, revision=1, now=T0)
    assert state.responses[1].clock_skew is False and state.responses[1].response_ms is not None


def test_screened_out_session_has_an_end_time() -> None:
    config, cells = load("strategy_demo")
    state = to_comprehension(config, cells[0])
    assert state.ended_at is None
    later = T0 + timedelta(minutes=1)
    for _ in range(2):
        state = fail(state, later)
    assert state.status == "screened_out" and state.ended_at == later
    done, _ = walk(start(config, cells[0], 4))
    assert done.ended_at is not None


def test_bool_revision_is_rejected() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 4)
    state = advance(state, {"consent": True}, revision=0, now=T0)
    with pytest.raises(ValueError, match="integer"):
        advance(state, {}, revision=True, now=T0)


def test_discarded_scratch_text_is_not_in_the_retry_hash() -> None:
    config, cells = load("hints_demo")  # record: false
    state = first_item_state(config, cells[0])
    a = advance(state, {"option": "A", "scratch": "one"}, revision=state.revision, now=T0)
    b = advance(state, {"option": "A", "scratch": "two"}, revision=state.revision, now=T0)
    assert a.last_payload_sha256 == b.last_payload_sha256
    rec_config, rec_cells = load("strategy_demo")  # record: true
    s = first_item_state(rec_config, rec_cells[0])
    c = advance(s, {"option": "A", "scratch": "one"}, revision=s.revision, now=T0)
    d = advance(s, {"option": "A", "scratch": "two"}, revision=s.revision, now=T0)
    assert c.last_payload_sha256 != d.last_payload_sha256


# ---------------------------------------------------------------- worked examples


@pytest.mark.parametrize("index", range(18))
def test_example_steps_appear_only_in_aided_blocks_after_the_aid(index: int) -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[index], 100 + index)
    final, seen = walk(state)
    kinds = [s.kind for s in state.steps]
    examples = [s for s in state.steps if s.kind == "example"]
    aided_blocks = {b for b, block in enumerate(state.selection.blocks) if block.aided}
    assert {s.block_index for s in examples} == aided_blocks and len(examples) == len(aided_blocks)
    assert all(s.aided is True for s in examples)
    for i, step in enumerate(state.steps):
        if step.kind == "example":
            # the aid step comes right before the example, and the block's first item right after
            assert (
                state.steps[i - 1].kind == "aid"
                and state.steps[i - 1].block_index == step.block_index
            )
            assert (
                state.steps[i + 1].kind == "item"
                and state.steps[i + 1].block_index == step.block_index
            )
            # the example is the one for the block's task type
            task_type = state.selection.blocks[step.block_index].task_type
            assert state.worked_example(step.example_id).task_type == task_type
    assert len(state.worked_examples) == len(aided_blocks)  # only those that can be shown
    # never scored, and the example responses carry no correctness
    responses = [r for r in final.responses if r.step_kind == "example"]
    assert len(responses) == len(examples) and all(r.correct is None for r in responses)
    assert sum(r.correct is not None for r in final.responses) == 6
    assert kinds.count("example") == len(aided_blocks)
    # the example is public on its step and nowhere else
    for step, public in zip(state.steps, seen, strict=True):
        assert (public.worked_example is not None) == (step.kind == "example")


def test_worked_example_step_is_public_and_leaks_no_scored_key() -> None:
    config, cells = load("strategy_demo")
    state = start(config, cells[0], 5)
    scored_prompts = {i.prompt for i in state.items}
    _, seen = walk(state)
    shown = [p for p in seen if p.kind == "example"]
    assert shown
    for public in shown:
        example = public.worked_example
        keys = {k for k in keys_in(json.loads(public.model_dump_json()))}
        assert "answer" not in keys  # the field is correct_option, as for practice feedback
        match = next(e for e in state.worked_examples if e.puzzle.prompt == example.prompt)
        assert example.correct_option == match.puzzle.answer
        assert example.solution == match.solution
        assert public.item is None and public.aid_text is None
        # the example puzzle is not one of the session's items (scored, practice or attention)
        assert example.prompt not in scored_prompts
        assert match.example_id not in {i.item_id for i in state.items}
    # no other public state carries an example prompt or solution, and the example states
    # carry no prompt of any item in the session
    dumped_examples = [(e.puzzle.prompt, e.solution) for e in state.worked_examples]
    for public in seen:
        text = public.model_dump_json()
        if public.kind != "example":
            assert not any(p in text or s in text for p, s in dumped_examples)
        else:
            assert not any(json.dumps(p)[1:-1] in text for p in scored_prompts)


def test_example_submit_takes_an_empty_payload_and_is_not_scored_or_flagged() -> None:
    from engine.quality import assess

    config, cells = load("strategy_demo")
    state = start(config, cells[0], 5)
    clock = T0
    item_no = 0
    while state.status == "in_progress":
        step = state.current_step
        if step.kind == "example":
            with pytest.raises(PayloadError):
                advance(state, {"option": "A"}, revision=state.revision, now=clock)
            dt = timedelta(0)  # an instant click through the example
        elif step.kind == "item":
            dt = timedelta(seconds=[12, 25, 8, 40, 15, 31, 19][item_no % 7])
            item_no += 1
        else:
            dt = timedelta(seconds=5)
        clock += dt
        state = advance(state, payload_for(state), revision=state.revision, now=clock)
    report = assess(state)
    assert report.flags == () and report.scored_items == 6 and report.timed_items == 6
    example = next(r for r in state.responses if r.step_kind == "example")
    assert example.response_ms == 0 and example.correct is None and example.chosen_option is None


def test_no_example_steps_when_the_flow_switch_is_off_or_unaided() -> None:
    config, cells = load("strategy_demo")
    off = config.model_copy(update={"flow": {**config.flow.model_dump(), "worked_example": False}})
    state = start(off, cells[0], 5)
    assert not any(s.kind == "example" for s in state.steps)
    assert state.worked_examples == () and state.worked_examples_sha256 is None
    hints, hint_cells = load("hints_demo")
    for cell in hint_cells:
        assert not any(s.kind == "example" for s in start(hints, cell, 5).steps)


def test_worked_examples_are_frozen_with_a_hash(tmp_path: Path) -> None:
    config, cells = load("strategy_demo")
    rels = (
        config.materials.problems,
        config.materials.aid_library,
        config.materials.worked_examples,
    )
    for rel in rels:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    state = start(config, cells[0], 3, root=tmp_path)
    expected = hashlib.sha256((ROOT / config.materials.worked_examples).read_bytes()).hexdigest()
    assert state.worked_examples_sha256 == expected
    (tmp_path / config.materials.worked_examples).write_text("examples: []\n")  # changed later
    final, _ = walk(state)  # the frozen copies are still used
    assert final.status == "complete"


# ---------------------------------------------------------------- attention item blends in


def _items_of_block(state: SessionState, seen: list, block_index: int) -> list:
    return [
        (step, public.item)
        for step, public in zip(state.steps, seen, strict=True)
        if step.kind == "item" and step.block_index == block_index
    ]


@pytest.mark.parametrize("display", ["before_block", "with_each_item", "both"])
@pytest.mark.parametrize("seed", [1, 2])
def test_attention_item_looks_like_its_blocks_items_in_strategy_demo(
    display: str, seed: int
) -> None:
    config, cells = load("strategy_demo")
    config = with_materials(config, aid_display=display)
    for cell in cells[:3]:
        state, seen = walk(start(config, cell, seed))
        block = state.selection.attention.block_index
        rows = _items_of_block(state, seen, block)
        attention = [(s, i) for s, i in rows if s.is_attention]
        scored = [(s, i) for s, i in rows if not s.is_attention]
        assert len(attention) == 1
        _, att_item = attention[0]
        if state.steps[state.steps.index(attention[0][0])].aided and display != "before_block":
            texts = {i.aid_text for _, i in scored}
            assert len(texts) == 1 and None not in texts
            assert att_item.aid_text in texts
            assert att_item.aid_label == config.materials.aid_label
        else:  # unaided block, or before_block (no aid on items)
            assert att_item.aid_text is None and att_item.aid_label is None
        # same number of options as the block's items (the most common count)
        counts = [len(i.options) for _, i in scored]
        assert len(att_item.options) <= max(counts, key=counts.count)
        assert [o.id for o in att_item.options] == list("ABCDE"[: len(att_item.options)])
        assert '"answer"' not in seen[state.steps.index(attention[0][0])].model_dump_json()


def test_attention_item_options_follow_the_block_and_answer_is_remapped() -> None:
    config, cells = load("strategy_demo")
    saw_trim = False
    for seed in range(1, 9):
        state, seen = walk(start(config, cells[0], seed))
        att = state.selection.attention
        item = state.item(att.item_id)
        shown = [o.text for o in item.options]
        original = ["Red", "Green", "Blue", "Gray"]
        assert "Blue" in shown  # the correct option is always kept
        assert shown == [t for t in original if t in shown]  # original order
        assert item.options[ord(item.answer) - 65].text == "Blue"
        saw_trim |= len(shown) < 4
        # answering with the remapped answer passes the attention check
        correct = [r for r in state.responses if r.is_attention][0]
        assert correct.chosen_option is not None
    assert saw_trim  # truth_chain blocks have 2 options, so some seeds trim


def test_attention_response_aid_source_matches_what_was_shown() -> None:
    config, cells = load("strategy_demo")
    for display in ("before_block", "with_each_item", "both"):
        config_d = with_materials(config, aid_display=display)
        cell = next(c for c in cells if len(c.aided) == 1)
        state, _ = walk(start(config_d, cell, 5))
        sources = {a.aid_id: a.source for a in state.aids}
        att_resp = next(r for r in state.responses if r.is_attention)
        att_step = next(s for s in state.steps if s.is_attention)
        if att_step.aided:
            assert att_resp.aid_source == sources[state.selection.attention.aid_id]
            assert att_resp.aid_source != "none"
        else:
            assert att_resp.aid_source == "none"
        assert att_resp.correct is None and att_resp.task_type is None
        assert att_resp.aided == att_step.aided


def test_attention_item_has_a_hint_in_aided_hints_demo_and_none_when_unaided() -> None:
    config, cells = load("hints_demo")
    for condition in ("hint", "no_hint"):
        cell = next(c for c in cells if c.condition == condition)
        state, seen = walk(start(config, cell, 7))
        step_i = next(i for i, s in enumerate(state.steps) if s.is_attention)
        item = seen[step_i].item
        if condition == "hint":
            assert item.aid_text is not None and item.aid_label == config.materials.aid_label
            assert state.aid(state.steps[step_i].aid_id).item_id == "attn-01"
        else:
            assert item.aid_text is None and item.aid_label is None
        # it is still in "Puzzle N of M" and never scored
        assert seen[step_i].progress.total == 9
        assert next(r for r in state.responses if r.is_attention).correct is None


def test_public_state_tells_item_steps_which_events_and_honeypot_the_study_uses() -> None:
    config, cells = load("strategy_demo")
    item_state = public_state(first_item_state(config, cells[0]))
    assert set(item_state.log_events) == set(config.checks.log_events)
    assert item_state.honeypot_field is config.checks.honeypot_field
    # Other steps carry neither field.
    first = public_state(start(config, cells[0]))
    assert first.log_events is None
    assert first.honeypot_field is None
