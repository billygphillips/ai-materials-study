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


def test_between_text_says_some_participants_see_the_aid() -> None:
    config, _ = load("hints_demo")
    text = build_instructions(config)
    assert "9 puzzles" in text and "anagram" in text
    assert '"Hint"' in text
    assert "Some participants see" in text
    assert "next to each puzzle" in text and "on its own page" not in text
    assert "1 practice puzzle " in text


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_no_keys_expectations_or_sources_in_text_or_title(name: str) -> None:
    config, state = _instructions_state(name)
    shown = public_state(state)
    blob = (shown.text + " " + shown.title).lower()
    for word in (
        "better",
        "improve",
        "helps",
        "helpful",
        "hypothes",
        "expect",
        "ai-written",
        "human-written",
    ):
        assert word not in blob
    for source in ("ai", "human", "generic"):
        assert f" {source} " not in blob
    for item in state.items:
        assert item.answer not in (shown.text or "") or len(item.answer) < 3
    for q in config.flow.comprehension_check.questions:
        assert q.prompt not in shown.text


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


def test_other_text_steps_unchanged() -> None:
    config, cells = load("strategy_demo")
    state = make_state(config, cells[0], 1, root=ROOT, now=T0)
    assert public_state(state).text == "TODO(Billy): text"  # consent is still a placeholder
