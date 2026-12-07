"""The drafted text of the participant steps (engine/step_text.py) and the demo questions."""

import re
from datetime import UTC, datetime

import pytest

from engine.instructions import build_instructions
from engine.state import make_state, public_state
from tests.session_builders import ROOT, load

T0 = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
# Words that would tell an unaided participant that an aid exists (the hints demo's aid is a hint).
AID_WORDS = re.compile(
    r"\b(hints?|aids?|strateg(?:y|ies)|tips?|clues?|assist(?:ance)?|guidance)\b", re.I
)
HOPE_WORDS = ("better", "improve", "helps", "helpful", "hypothes", "expect", "raise")


def _states(name: str, *, aided: bool):
    config, cells = load(name)
    cell = next(c for c in cells if bool(c.aided) == aided)
    return config, make_state(config, cell, 1, root=ROOT, now=T0)


def _all_texts(state) -> list[str]:
    """The text of every step in the session, plus the screened-out text."""
    texts = []
    for i in range(len(state.steps)):
        shown = public_state(state.model_copy(update={"current": i}))
        if shown.text:
            texts.append(shown.text)
    out = state.model_copy(update={"status": "screened_out"})
    texts.append(public_state(out).text)
    return texts


def test_hints_demo_questions_and_unaided_texts_never_mention_an_aid() -> None:
    # Between design: the comprehension questions are shared by both conditions, and the
    # unaided group is never told an aid exists.
    config, state = _states("hints_demo", aided=False)
    texts = [config.participant_title, build_instructions(config, aided=False), *_all_texts(state)]
    for q in config.flow.comprehension_check.questions:
        texts.append(q.prompt)
        texts.extend(o.text for o in q.options)
    for text in texts:
        assert not AID_WORDS.search(text), text
        assert not any(w in text.lower() for w in HOPE_WORDS), text


def test_the_aid_word_check_can_fail() -> None:
    assert AID_WORDS.search("You may use the hint.")
    assert AID_WORDS.search("Some puzzles come with a strategy.")


@pytest.mark.parametrize("name", ["strategy_demo", "hints_demo"])
def test_questions_have_four_options_one_answer_and_no_placeholder(name: str) -> None:
    config, state = _states(name, aided=True)
    for q in config.flow.comprehension_check.questions:
        assert [o.id for o in q.options] == ["A", "B", "C", "D"]
        assert q.answer in {"A", "B", "C", "D"}
    for text in _all_texts(state):
        assert "TODO" not in text


def test_questions_are_true_of_the_generated_instructions() -> None:
    hints, _ = load("hints_demo")
    q = {x.id: x for x in hints.flow.comprehension_check.questions}
    right = {k: next(o.text for o in v.options if o.id == v.answer) for k, v in q.items()}
    instructions = build_instructions(hints, aided=True)
    assert "exactly one is correct" in instructions and right["q1"] == "Exactly one"
    assert "without outside help" in instructions and "without outside help" in right["q2"]

    strategy, _ = load("strategy_demo")
    q = {x.id: x for x in strategy.flow.comprehension_check.questions}
    right = {k: next(o.text for o in v.options if o.id == v.answer) for k, v in q.items()}
    instructions = build_instructions(strategy)
    assert "if you do not pass, the study ends" in instructions and right["q1"] == "The study ends"
    assert right["q2"] == "It is your choice whether to use it"
    assert "You may use it or not" in instructions
    assert strategy.flow.comprehension_check.questions[1].prompt.startswith(
        "Some groups of puzzles come with a strategy"
    )


def test_text_steps_have_text_and_live_consent_has_no_demo_note() -> None:
    config, state = _states("strategy_demo", aided=True)
    kinds = {s.kind for s in state.steps}
    assert {"consent", "comprehension", "recall", "feedback", "final", "complete"} <= kinds
    texts = _all_texts(state)
    assert all(t.strip() for t in texts)
    live = config.model_copy(update={"mode": "live"})
    from engine.step_text import complete_text, consent_text

    assert "demonstration" in consent_text(config)
    assert "demonstration" not in consent_text(live)
    assert "demonstration" not in complete_text(live)
