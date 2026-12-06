"""Aid model and loader.

An "aid" is the help a participant may see before a puzzle: a strategy (a short written
procedure) or a hint (a nudge for one puzzle). A library is a JSONL file: one JSON object
per line, one aid per line. This module defines what one aid looks like and reads the file.

Strategies are general: they have no `item_id` and apply to every puzzle of their
`task_type`. A hint is tied to one puzzle through `item_id`, the `item_id` of an item in the
problems file. Later modules (selection, scoring) read libraries with `load_aids`.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import Field, ValidationError

from engine.base import FrozenModel
from engine.materials import MaterialsError


class Aid(FrozenModel):
    aid_id: str = Field(min_length=1, description="Unique identifier of the aid in its file.")
    text: str = Field(
        min_length=1, description="The strategy or hint text shown to the participant."
    )
    task_type: str = Field(
        min_length=1, description="Task type the aid is written for, for example truth_chain."
    )
    source: str = Field(
        min_length=1, description="Where the aid came from, for example demo_run_001."
    )
    generation: int = Field(ge=0, description="Generation of the search run that produced the aid.")
    score: float = Field(description="Score the aid earned in its source run (invented for demos).")
    is_fake: bool = Field(description="True for invented demo content. Live mode refuses it.")
    item_id: str | None = Field(
        default=None,
        min_length=1,
        description="For a hint: the item it belongs to. Empty for a general strategy.",
    )


def load_aids(path: str | Path) -> tuple[Aid, ...]:
    """Read a JSONL aid library. Raises MaterialsError naming the file, line and field."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise MaterialsError(f"{path}: cannot read file: {exc.strerror}") from exc
    return parse_aids(text, path)


def parse_aids(text: str, path: str | Path) -> tuple[Aid, ...]:
    """Parse the text of a JSONL aid library (`path` only labels messages)."""
    lines = text.splitlines()
    aids: list[Aid] = []
    problems: list[str] = []
    seen: set[str] = set()
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            aid = Aid.model_validate(json.loads(line))
        except json.JSONDecodeError as exc:
            problems.append(f"{path}: line {number}: invalid JSON: {exc.msg}")
            continue
        except ValidationError as exc:
            for err in exc.errors():
                where = ".".join(str(p) for p in err["loc"]) or "(object)"
                problems.append(f"{path}: line {number}: {where}: {err['msg']}")
            continue
        if aid.aid_id in seen:
            problems.append(f"{path}: line {number}: duplicate aid_id '{aid.aid_id}'")
        seen.add(aid.aid_id)
        aids.append(aid)
    if problems:
        raise MaterialsError("\n".join(problems))
    return tuple(aids)
