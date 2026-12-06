"""Puzzle item model and loader.

A study's problems file is a YAML mapping with one key, `items`, a list of puzzle items.
This module defines what one item looks like and reads the file. It owns the item model;
the generator (`materials/generate.py`) writes files in this format, and later modules
(selection, scoring) read them with `load_items`.

The answer key (`answer`) lives in the item. It is for server-side scoring only and must
never be sent to a browser.
"""

from __future__ import annotations

import string
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, ValidationError, model_validator

from engine.base import FrozenModel
from engine.yaml_io import parse_yaml


class MaterialsError(ValueError):
    """A materials file could not be read or is invalid. The message names file and fields."""


class Option(FrozenModel):
    id: str = Field(description="Option letter shown to the participant: A, B, C, ...")
    text: str = Field(min_length=1, description="Text of the option.")


def check_options_and_answer(options: tuple[Option, ...], answer: str) -> None:
    """Options are A, B, C, ... in order with distinct texts, and the answer is one of them.
    Shared with the worked example model. Raises ValueError."""
    ids = [option.id for option in options]
    expected = list(string.ascii_uppercase[: len(ids)])
    if ids != expected:
        raise ValueError(f"option ids must be {expected} in order, got {ids}")
    if len({option.text for option in options}) != len(ids):
        raise ValueError("option texts must be distinct")
    if answer not in ids:
        raise ValueError(f"answer '{answer}' is not one of the option ids {ids}")


class Item(FrozenModel):
    item_id: str = Field(min_length=1, description="Unique identifier of the item in its file.")
    task_type: str = Field(
        min_length=1, description="Task type, for example truth_chain, or attention_check."
    )
    prompt: str = Field(min_length=1, description="The puzzle text shown to the participant.")
    options: tuple[Option, ...] = Field(
        min_length=2, description="Multiple-choice options with ids A, B, C, ... in order."
    )
    answer: str = Field(description="Id of the one correct option. Server-side only.")
    difficulty: int = Field(
        ge=1,
        description="Size of the puzzle. Its scale depends on the task type: people for "
        "truth_chain, swaps for swap_tracking, clues for order_deduction, letters for anagram.",
    )
    seed: int = Field(
        description="Seed of the generator run that produced this item (hand-written items "
        "use a placeholder such as 0)."
    )
    generator_version: str = Field(description="Version of the generator that produced the item.")
    is_fake: bool = Field(description="True for invented demo content. Live mode refuses it.")
    is_practice: bool = Field(description="Practice item: shown with feedback, never scored.")
    is_attention: bool = Field(description="Attention-check item: never counted as a puzzle.")

    @model_validator(mode="after")
    def _options_and_answer_are_consistent(self) -> Item:
        check_options_and_answer(self.options, self.answer)
        if self.is_practice and self.is_attention:
            raise ValueError("an item cannot be both practice and attention")
        return self


def load_items(path: str | Path) -> tuple[Item, ...]:
    """Read a puzzle items file. Raises MaterialsError naming the file and field."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MaterialsError(f"{path}: cannot read file: {exc.strerror}") from exc
    return parse_items(text, path)


def parse_items(text: str, path: str | Path) -> tuple[Item, ...]:
    """Parse the text of a puzzle items file (`path` only labels messages)."""
    try:
        data: Any = parse_yaml(text)
    except yaml.YAMLError as exc:
        raise MaterialsError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict) or set(data) != {"items"} or not isinstance(data["items"], list):
        raise MaterialsError(
            f"{path}: the file must be a mapping with a single key 'items' (a list)"
        )
    items: list[Item] = []
    problems: list[str] = []
    for index, raw in enumerate(data["items"]):
        try:
            items.append(Item.model_validate(raw))
        except ValidationError as exc:
            for err in exc.errors():
                where = ".".join(["items", str(index), *(str(p) for p in err["loc"])])
                problems.append(f"{path}: {where}: {err['msg']}")
    seen: set[str] = set()
    for item in items:
        if item.item_id in seen:
            problems.append(f"{path}: items: duplicate item_id '{item.item_id}'")
        seen.add(item.item_id)
    if problems:
        raise MaterialsError("\n".join(problems))
    return tuple(items)
