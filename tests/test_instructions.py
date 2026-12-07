"""Instructions and the participant title are built from the config (#67)."""

import json
from datetime import UTC, datetime

import pytest

from engine.config import ConfigError, validate_config
from engine.instructions import build_instructions
from engine.state import make_state, public_state
from tests.session_builders import ROOT, load

T0 = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def _raw(name: str) -> dict:
    import yaml

    return yaml.safe_load((ROOT / "config" / f"{name}.yaml").read_text())


def _instructions_state(name: str):
    config, cells = load(name)
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    while state.current_step.kind != "instructions":
        state = state.model_copy(update={"current": state.current + 1})
    return config, state


def test_within_text_names_tasks_count_label_and_steps() -> None:
    config, _ = load("strategy_demo")
    text = build_instructions(config)
    assert "7 puzzles" in text  # 3 types x 2 items + the attention item
    for kind in ("truth chain", "swap tracking", "order deduction"):
        assert kind in text
    assert '"Strategy"' in text
    assert "Some groups of puzzles come with" in text
    assert "3 practice puzzles" in text and "comprehension check" in text
    assert "on its own page" in text and "next to each puzzle" in text  # aid_display: both


def _between_cells():
    config, cells = load("hints_demo")
    aided = next(c for c in cells if c.aided)
    unaided = next(c for c in cells if not c.aided)
    return config, aided, unaided


def test_between_aided_text_has_the_aid_sentence_only_for_them() -> None:
    config, _, _ = _between_cells()
    text = build_instructions(config, aided=True)
    assert "9 puzzles" in text and "anagram" in text
    assert 'Your puzzles come with a "Hint"' in text
    assert "next to each puzzle" in text and "on its own page" not in text
    assert "some do not" not in text and "Some participants" not in text
    assert "1 practice puzzle " in text


def test_between_unaided_text_never_mentions_an_aid() -> None:
    config, _, _ = _between_cells()
    text = build_instructions(config, aided=False)
    assert "9 puzzles" in text and "anagram" in text
    for word in ("Hint", "hint", "aid", "Some participants", "other participants"):
        assert word not in text


@pytest.mark.parametrize("which", ["aided", "unaided"])
def test_public_state_uses_the_participants_condition(which: str) -> None:
    config, aided, unaided = _between_cells()
    cell = aided if which == "aided" else unaided
    state = make_state(config, cell, 1, root=ROOT, now=T0)
    while state.current_step.kind != "instructions":
        state = state.model_copy(update={"current": state.current + 1})
    assert ('"Hint"' in public_state(state).text) == (which == "aided")


def test_within_text_is_the_same_for_every_cell() -> None:
    config, cells = load("strategy_demo")
    assert build_instructions(config, aided=True) == build_instructions(config, aided=False)


def test_text_mentions_recall_feedback_final_and_attempts_from_config() -> None:
    data = _raw("strategy_demo")
    data["flow"]["recall_question_per_block"] = True
    data["flow"]["feedback_after_block"] = True
    data["flow"]["final_questions"] = ["q_a", "q_b"]
    data["flow"]["comprehension_check"]["max_attempts"] = 3
    config, _ = validate_config(data)
    text = build_instructions(config)
    assert "a short question and a short message" in text
    assert "2 short questions" in text
    assert "You have 3 attempts" in text and "the study ends" in text
    data["flow"]["comprehension_check"]["must_pass"] = False
    config, _ = validate_config(data)
    assert "attempt" not in build_instructions(config)


def _assert_no_keys(state, text: str) -> None:
    """Fails if the text contains the text of a correct option, a comprehension answer or a
    worked solution, or if the public state has an answer field."""
    for item in state.items:
        correct = next(o.text for o in item.options if o.id == item.answer)
        assert correct not in text, "a correct option's text is in the instructions"
    check = state.config.flow.comprehension_check
    for q in check.questions:
        right = next(o.text for o in q.options if o.id == q.answer)
        assert right not in text
    for example in state.worked_examples:
        assert example.solution not in text
    dumped = json.dumps(public_state(state).model_dump(mode="json"))
    assert '"answer"' not in dumped and '"correct"' not in dumped


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_no_keys_expectations_or_sources_in_text_or_title(name: str) -> None:
    config, state = _instructions_state(name)
    shown = public_state(state)
    _assert_no_keys(state, shown.text)
    blob = (shown.text + " " + shown.title).lower()
    for word in ("better", "improve", "helps", "helpful", "hypothes", "expect"):
        assert word not in blob
    for source in ("ai-written", "human-written", " ai ", " human ", " generic "):
        assert source not in blob


def test_the_key_check_can_fail() -> None:
    """Inject a correct option's text into an override: the check must catch it."""
    config, state = _instructions_state("strategy_demo")
    item = state.items[0]
    correct = next(o.text for o in item.options if o.id == item.answer)
    with pytest.raises(AssertionError):
        _assert_no_keys(state, f"Hint: the answer is {correct}")


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_participants_never_see_researcher_title(name: str) -> None:
    config, state = _instructions_state(name)
    assert public_state(state).title == config.participant_title != config.title
    dumped = json.dumps(public_state(state).model_dump(mode="json"))
    assert config.title not in dumped
    assert config.public_description not in dumped or config.public_description == ""


def test_demo_configs_have_neutral_participant_titles() -> None:
    assert load("strategy_demo")[0].participant_title == "Solving short reasoning puzzles"
    assert load("hints_demo")[0].participant_title == "Solving short word puzzles"


def test_participant_title_default_is_neutral() -> None:
    data = _raw("strategy_demo")
    del data["participant_title"]
    config, _ = validate_config(data)
    assert config.participant_title == "A short research study"


@pytest.mark.parametrize("bad", ["", "   ", "x" * 81, "ab"])
def test_participant_title_validated(bad: str) -> None:
    data = _raw("strategy_demo")
    data["participant_title"] = bad
    with pytest.raises(ConfigError):
        validate_config(data)


def test_override_replaces_generated_text() -> None:
    data = _raw("strategy_demo")
    data["flow"]["instructions_text"] = "Please read each puzzle carefully.\n\nThen choose one."
    config, _ = validate_config(data)
    assert build_instructions(config).startswith("Please read each puzzle")
    state = make_state(config, load("strategy_demo")[1][0], 1, root=ROOT, now=T0)
    while state.current_step.kind != "instructions":
        state = state.model_copy(update={"current": state.current + 1})
    assert public_state(state).text == config.flow.instructions_text


@pytest.mark.parametrize("bad", ["", "   ", "too short", "x" * 3001])
def test_override_validated(bad: str) -> None:
    data = _raw("strategy_demo")
    data["flow"]["instructions_text"] = bad
    with pytest.raises(ConfigError):
        validate_config(data)


def test_consent_text_is_drafted() -> None:
    config, cells = load("strategy_demo")
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    text = public_state(state).text
    assert "voluntary" in text and "demonstration" in text  # demo mode says so
    assert "TODO" not in text
