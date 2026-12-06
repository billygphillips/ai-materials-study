"""Server-side scoring.

Only scored puzzle items are scored. Practice items are never scored (the participant gets
feedback instead, see `practice_feedback`) and attention items are never scored (they are
checked by the quality flags). `score` refuses both, so a bug in the state machine cannot
quietly put a practice or attention answer into the analysis.

The answer key is the `answer` field of the item frozen into the session. Nothing here is
sent to a browser.
"""

from __future__ import annotations

from pydantic import Field

from engine.base import FrozenModel
from engine.materials import Item


class ScoringError(ValueError):
    """The response cannot be scored (unknown option, or an item that is never scored)."""


class ScoreResult(FrozenModel):
    correct: bool = Field(description="True if the chosen option is the item's answer.")
    response_ms: int | None = Field(
        default=None, description="Time from step shown to submit in milliseconds, if known."
    )


class PracticeFeedback(FrozenModel):
    """What a participant is told after a practice item. Not a score and never analysed."""

    item_id: str = Field(description="The practice item just answered.")
    chosen_option: str = Field(description="The option the participant chose.")
    correct_option: str = Field(description="The practice item's correct option, shown to them.")
    was_correct: bool = Field(description="True if the participant chose the correct option.")


def _check_option(item: Item, chosen_option: str) -> None:
    if chosen_option not in {option.id for option in item.options}:
        raise ScoringError(f"'{chosen_option}' is not an option of item '{item.item_id}'")


def score(item: Item, chosen_option: str, response_ms: int | None = None) -> ScoreResult:
    """Score one answer to a scored puzzle item against its answer key."""
    if item.is_practice or item.is_attention:
        kind = "practice" if item.is_practice else "attention"
        raise ScoringError(f"item '{item.item_id}' is a {kind} item and is never scored")
    _check_option(item, chosen_option)
    return ScoreResult(correct=chosen_option == item.answer, response_ms=response_ms)


def practice_feedback(item: Item, chosen_option: str) -> PracticeFeedback:
    """Feedback for a practice item (the only place an answer is revealed to a participant)."""
    if not item.is_practice:
        raise ScoringError(f"item '{item.item_id}' is not a practice item")
    _check_option(item, chosen_option)
    return PracticeFeedback(
        item_id=item.item_id,
        chosen_option=chosen_option,
        correct_option=item.answer,
        was_correct=chosen_option == item.answer,
    )
