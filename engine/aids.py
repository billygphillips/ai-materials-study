"""Aid model and loader.

An "aid" is any written help a participant may see with a puzzle: AI-generated or
human-written, for example a strategy, a hint or a worked explanation. The demos use
strategies and hints, but the engine treats all aids alike. A library is a JSONL file: one
JSON object per line, one aid per line. This module defines what one aid looks like and
reads the file.

A general aid has no `item_id` and applies to every puzzle of its `task_type`. An item-specific
aid is tied to one puzzle through `item_id`, the `item_id` of an item in the problems file.
Later modules (selection, scoring) read libraries with `load_aids`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError, model_validator

from engine.base import FrozenModel
from engine.config import StudyConfig
from engine.materials import MaterialsError

AidSource = Literal["ai", "human", "generic", "none"]
SOURCES = ("ai", "human", "generic", "none")


class Aid(FrozenModel):
    aid_id: str = Field(min_length=1, description="Unique identifier of the aid in its file.")
    text: str = Field(min_length=1, description="The aid text shown to the participant.")
    task_type: str = Field(
        min_length=1, description="Task type the aid is written for, for example truth_chain."
    )
    source: AidSource = Field(
        description="Who or what wrote the aid: ai, human, generic (not specific to a task, "
        "for example 'check each step') or none (an explicit empty aid). Recorded on every "
        "response so a study can compare aids by origin. Hidden from participants."
    )
    source_run: str | None = Field(
        default=None,
        min_length=1,
        description="Identifier of the search run that produced the aid, for example "
        "demo_run_001 (this was called `source` before the aid source field existed).",
    )
    generation: int | None = Field(
        default=None,
        ge=0,
        description="Generation of the search run that produced the aid, if it came from one.",
    )
    score: float | None = Field(
        default=None,
        description="Score the aid earned in its source run, if it has one (invented for demos).",
    )
    is_fake: bool = Field(description="True for invented demo content. Live mode refuses it.")
    item_id: str | None = Field(
        default=None,
        min_length=1,
        description="For an item-specific aid (such as a hint): the item it belongs to. "
        "Empty for a general aid (such as a strategy).",
    )

    @model_validator(mode="before")
    @classmethod
    def _refuse_old_format(cls, data: object) -> object:
        """Say exactly what to change in a library written before the `source` field."""
        if not isinstance(data, dict):
            return data
        if "author_type" in data:
            raise ValueError(
                "old aid format: `author_type` was removed. Delete it and set `source` to "
                "ai, human, generic or none (`mixed` no longer exists)"
            )
        if "source" in data and data["source"] not in SOURCES:
            raise ValueError(
                f"old aid format: `source` is now the aid's origin (one of ai, human, generic, "
                f"none), not a run identifier. Rename the field `source` ({data['source']!r}) "
                "to `source_run` and add a new `source`"
            )
        return data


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


def aid_libraries(config: StudyConfig) -> tuple[tuple[str | None, str], ...]:
    """The aid library files of a study as (arm name, path) pairs. A study without arms has
    one library and no arm name; a study with arms has one library per aid arm."""
    if config.arms is None:
        assert config.materials.aid_library is not None  # config validation guarantees it
        return ((None, config.materials.aid_library),)
    return tuple((arm.name, arm.aid_library) for arm in config.arms.aid_arms)


def combined_aid_sha256(parts: dict[str | None, str]) -> str:
    """One SHA-256 for a study's aid libraries, from the SHA-256 of each file by arm name.

    A study without arms has the single entry `None`: its value is returned unchanged, so the
    stored hash of every existing study is the hash of its file, as before. With arms, the
    hash covers every library and the arm each belongs to."""
    if set(parts) == {None}:
        return parts[None]
    lines = "".join(f"{name}:{digest}\n" for name, digest in parts.items())
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def aid_library_hashes(config: StudyConfig, root: str | Path) -> dict[str | None, str]:
    """SHA-256 of each aid library file, by arm name (`None` for a study without arms)."""
    return {
        name: hashlib.sha256((Path(root) / path).read_bytes()).hexdigest()
        for name, path in aid_libraries(config)
    }
