"""Worked example model and loader.

A worked example is a small solved puzzle shown before the scored items of an aided block:
the puzzle, its correct answer and a step-by-step solution that applies a strategy. It is
teaching material, not a test, so unlike a scored item its answer is meant to be shown
(and it is never scored). The file is a YAML mapping with one key, `examples`, a list of
examples, one per task type. The puzzle is generated (`materials/generate.py`); the solution
is written by hand. An example's id is never an item id, and its puzzle is never a study
puzzle (`engine/validate.py` checks both).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, ValidationError, model_validator

from engine.base import FrozenModel
from engine.materials import MaterialsError, Option, check_options_and_answer
from engine.yaml_io import parse_yaml


class ExamplePuzzle(FrozenModel):
    prompt: str = Field(min_length=1, description="The puzzle text of the example.")
    options: tuple[Option, ...] = Field(
        min_length=2, description="Multiple-choice options with ids A, B, C, ... in order."
    )
    answer: str = Field(description="Id of the correct option. Shown with the worked example.")

    @model_validator(mode="after")
    def _options_and_answer_are_consistent(self) -> ExamplePuzzle:
        check_options_and_answer(self.options, self.answer)
        return self


class WorkedExample(FrozenModel):
    example_id: str = Field(
        min_length=1, description="Unique id of the example; never the id of a puzzle item."
    )
    task_type: str = Field(min_length=1, description="Task type the example teaches.")
    puzzle: ExamplePuzzle = Field(description="The example puzzle: prompt, options and answer.")
    solution: str = Field(
        min_length=1,
        description="Step-by-step solution. Its last line must be 'Answer: <option id> ...' "
        "and name the puzzle's correct option.",
    )
    is_fake: bool = Field(description="True for invented demo content. Live mode refuses it.")

    @model_validator(mode="after")
    def _solution_states_the_right_answer(self) -> WorkedExample:
        last = self.solution.strip().splitlines()[-1].strip()
        # The option id must be the whole word after "Answer: " ("Answer: AB" is not "A").
        if not re.match(rf"Answer: {re.escape(self.puzzle.answer)}(?!\w)", last):
            raise ValueError(
                f"the solution's last line must be 'Answer: {self.puzzle.answer}' (the puzzle's "
                f"correct option) followed by a space, punctuation or the end of the line, "
                f"got '{last}'"
            )
        return self


def load_worked_examples(path: str | Path) -> tuple[WorkedExample, ...]:
    """Read a worked examples file. Raises MaterialsError naming the file and field."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MaterialsError(f"{path}: cannot read file: {exc.strerror}") from exc
    return parse_worked_examples(text, path)


def parse_worked_examples(text: str, path: str | Path) -> tuple[WorkedExample, ...]:
    """Parse the text of a worked examples file (`path` only labels messages)."""
    try:
        data: Any = parse_yaml(text)
    except yaml.YAMLError as exc:
        raise MaterialsError(f"{path}: invalid YAML: {exc}") from exc
    if (
        not isinstance(data, dict)
        or set(data) != {"examples"}
        or not isinstance(data["examples"], list)
    ):
        raise MaterialsError(
            f"{path}: the file must be a mapping with a single key 'examples' (a list)"
        )
    examples: list[WorkedExample] = []
    problems: list[str] = []
    for index, raw in enumerate(data["examples"]):
        try:
            examples.append(WorkedExample.model_validate(raw))
        except ValidationError as exc:
            for err in exc.errors():
                where = ".".join(["examples", str(index), *(str(p) for p in err["loc"])])
                problems.append(f"{path}: {where}: {err['msg']}")
    seen: set[str] = set()
    for example in examples:
        if example.example_id in seen:
            problems.append(f"{path}: examples: duplicate example_id '{example.example_id}'")
        seen.add(example.example_id)
    if problems:
        raise MaterialsError("\n".join(problems))
    return tuple(examples)
