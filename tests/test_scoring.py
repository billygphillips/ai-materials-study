"""Tests for engine/scoring.py."""

import pytest

from engine.materials import Item, Option
from engine.scoring import ScoringError, practice_feedback, score


def make_item(**updates: object) -> Item:
    data = {
        "item_id": "x-1",
        "task_type": "demo",
        "prompt": "p",
        "options": (Option(id="A", text="one"), Option(id="B", text="two")),
        "answer": "B",
        "difficulty": 1,
        "seed": 0,
        "generator_version": "t",
        "is_fake": True,
        "is_practice": False,
        "is_attention": False,
    }
    return Item(**{**data, **updates})


def test_score_correct_and_incorrect_with_time() -> None:
    item = make_item()
    assert score(item, "B", 1500).correct is True
    assert score(item, "B", 1500).response_ms == 1500
    assert score(item, "A").correct is False


def test_score_rejects_unknown_option() -> None:
    with pytest.raises(ScoringError, match="not an option"):
        score(make_item(), "Z")


def test_score_refuses_practice_and_attention_items() -> None:
    with pytest.raises(ScoringError, match="practice"):
        score(make_item(is_practice=True), "B")
    with pytest.raises(ScoringError, match="attention"):
        score(make_item(is_attention=True), "B")


def test_practice_feedback_reveals_own_correct_option_only_for_practice() -> None:
    item = make_item(is_practice=True)
    fb = practice_feedback(item, "A")
    assert (fb.chosen_option, fb.correct_option, fb.was_correct) == ("A", "B", False)
    with pytest.raises(ScoringError, match="not a practice"):
        practice_feedback(make_item(), "A")
