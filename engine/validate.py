"""Cross-file validation of a study: the config plus the files it points to.

`load_config` (engine/config.py) checks one YAML file on its own. `validate_study` goes
further and opens the materials and aid library to check that they agree with the config
and with each other. It also holds the launch guard: a live study must not use fake
materials. It reads files by path only; there is no web, database or network code here.

Paths in the config (`materials.problems`, `materials.aid_library`,
`materials.worked_examples`) are relative to the repo root. By default the root is the
current directory; callers may pass another `root`.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from engine.aids import Aid, aid_libraries, load_aids
from engine.allowlist import AllowlistError, read_allowlist
from engine.config import ConfigError, StudyConfig, config_hash, load_config
from engine.design import DesignError, build_cells
from engine.examples import WorkedExample, load_worked_examples
from engine.materials import Item, MaterialsError, load_items
from engine.step_text import DEMO_NOTE
from engine.study_materials import StudyMaterials


@dataclass(frozen=True)
class ValidationReport:
    """Result of validate_study. The study is valid when `errors` is empty."""

    study_id: str | None
    config_hash: str | None
    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_study(config_path: str | Path, root: str | Path | None = None) -> ValidationReport:
    """Validate a study config and everything it points to. Never raises for bad input."""
    root_dir = Path(root) if root is not None else Path.cwd()
    try:
        config, warnings = load_config(config_path)
    except ConfigError as exc:
        return ValidationReport(None, None, tuple(str(exc).splitlines()), ())
    report = validate_loaded_study(config, tuple(warnings), root_dir, str(config_path))
    # The allowlist file is read here (startup and `cli validate`), not at every session start.
    try:
        read_allowlist(config, root_dir)
    except AllowlistError as exc:
        report = ValidationReport(
            report.study_id,
            report.config_hash,
            (*report.errors, f"{config_path}: {exc}"),
            report.warnings,
        )
    return report


def validate_loaded_study(
    config: StudyConfig,
    warnings: tuple[str, ...],
    root_dir: Path,
    source: str,
    materials: StudyMaterials | None = None,
) -> ValidationReport:
    """The checks of `validate_study` for a config that is already loaded.

    `materials` (already read and parsed, see engine/study_materials.py) replaces reading the
    files again; the checks are the same.

    The session state machine calls this at session start, so a study that does not
    validate (including a live study with fake materials) can never begin a session.
    `source` only labels messages.
    """
    errors: list[str] = []
    try:
        build_cells(config)
    except DesignError as exc:
        errors.append(f"{source}: design: {exc}")
    items = (
        materials.items
        if materials is not None
        else _load_or_report(load_items, root_dir / config.materials.problems, errors)
    )
    # One aid library, or one per aid arm. `aids` is every library together (None if one
    # could not be read, which has been reported).
    libraries: dict[str | None, tuple[Aid, ...]] = {}
    for arm_name, path in aid_libraries(config):
        loaded = (
            materials.libraries[arm_name][1]
            if materials is not None
            else _load_or_report(load_aids, root_dir / path, errors)
        )
        if loaded is not None:
            libraries[arm_name] = loaded
    aids = (
        tuple(a for lib in libraries.values() for a in lib)
        if len(libraries) == len(aid_libraries(config))
        else None
    )

    if items is not None:
        errors += _check_items(config, items, config.materials.problems)
    for arm_name, path in aid_libraries(config):
        if items is not None and arm_name in libraries:
            errors += _check_aids(config, items, libraries[arm_name], path)
    if config.arms is not None:
        errors += _check_arms(config, libraries)
    examples: tuple[WorkedExample, ...] | None = None
    if config.flow.worked_example:
        if config.materials.worked_examples is None:
            errors.append(
                f"{source}: flow.worked_example is true but materials.worked_examples is not set "
                "(point it at a worked examples file, or set flow.worked_example to false)"
            )
        else:
            examples = (
                materials.examples
                if materials is not None
                else _load_or_report(
                    load_worked_examples, root_dir / config.materials.worked_examples, errors
                )
            )
            if examples is not None:
                errors += _check_examples(config, examples, items, config.materials.worked_examples)
    elif config.materials.worked_examples is not None:
        warnings = (
            *warnings,
            f"{source}: materials.worked_examples is set but flow.worked_example is false, "
            "so the file is ignored",
        )
    errors += _launch_guard(config, items, aids, examples)
    return ValidationReport(config.study_id, config_hash(config), tuple(errors), warnings)


def _load_or_report(loader, path: Path, errors: list[str]):
    try:
        return loader(path)
    except MaterialsError as exc:
        lines = str(exc).splitlines()
        if "cannot read file" in str(exc):
            lines.append(
                "  (paths in a config are relative to the repo root: run from there or pass --root)"
            )
        errors.extend(lines)
        return None


# Keyword case-insensitive, letter uppercase only ("option a" is ordinary English). Optional
# brackets or quotes around the letter: option C, Option (C), option 'C', answer B, choice [D],
# and "the option labelled C". The word boundary stops "adoption A" from matching.
_BY_LETTER = re.compile(
    r"\b(?i:option|answer|choice)\s+(?:(?i:labell?ed|marked|named|called)\s+)?(?:number\s+)?"
    r"[(\[\'\"\u2018\u201c]?(?:[A-Z]|\d+)\b"
)
_BY_POSITION = re.compile(
    r"\b(?:first|second|third|fourth|fifth|last|top|bottom|final)\s+(?i:option|answer|choice)\b",
    re.IGNORECASE,
)


def _names_option_by_letter_or_position(prompt: str) -> bool:
    return bool(_BY_LETTER.search(prompt) or _BY_POSITION.search(prompt))


def _check_items(config: StudyConfig, items: tuple[Item, ...], name: str) -> list[str]:
    errors: list[str] = []
    scored = Counter(
        item.task_type for item in items if not item.is_practice and not item.is_attention
    )
    for task_type in config.design.task_types:
        if scored[task_type] == 0:
            errors.append(f"{name}: no scored items for task_type '{task_type}'")
        elif scored[task_type] < config.design.items_per_block:
            errors.append(
                f"{name}: task_type '{task_type}' has {scored[task_type]} scored items but "
                f"items_per_block is {config.design.items_per_block}"
            )
    if config.checks.attention_item and not any(item.is_attention for item in items):
        errors.append(
            f"{name}: checks.attention_item is true but the file has no is_attention item "
            "(add one, or set checks.attention_item to false)"
        )
    for item in items:
        # The attention item may be shown with fewer options (relabelled A, B, ...), so its
        # prompt must name the option by its text, not by a letter, number or position.
        if item.is_attention and _names_option_by_letter_or_position(item.prompt):
            errors.append(
                f"{name}: attention item '{item.item_id}' names an option by its letter or "
                "position (for example 'option C' or 'the third option'); name it by its "
                "text instead, because options are relabelled to match the block's items"
            )
    practice = sum(
        item.is_practice and item.task_type in config.design.task_types for item in items
    )
    if practice < config.practice_items:
        errors.append(
            f"{name}: practice_items is {config.practice_items} but the file has "
            f"{practice} practice items for the design's task types"
        )
    return errors


def _check_arms(config: StudyConfig, libraries: dict[str | None, tuple[Aid, ...]]) -> list[str]:
    """Checks that only make sense across the aid libraries of a study with arms."""
    assert config.arms is not None
    errors: list[str] = []
    seen: dict[str, str] = {}
    for arm in config.arms.aid_arms:
        for aid in libraries.get(arm.name, ()):
            # An arm's declared source must be what its aids say, so the label of the arm and
            # the data recorded with each response cannot disagree.
            if aid.source != arm.source:
                errors.append(
                    f"{arm.aid_library}: aid '{aid.aid_id}' has source '{aid.source}' but "
                    f"arm '{arm.name}' declares source '{arm.source}'"
                )
            # Frozen sessions find an aid by id, so ids must not repeat across libraries.
            if aid.aid_id in seen:
                errors.append(
                    f"{arm.aid_library}: aid_id '{aid.aid_id}' is also used in {seen[aid.aid_id]}; "
                    "aid ids must be unique across the libraries of all arms"
                )
            seen[aid.aid_id] = arm.aid_library
    return errors


def _check_aids(
    config: StudyConfig, items: tuple[Item, ...], aids: tuple[Aid, ...], name: str
) -> list[str]:
    errors: list[str] = []
    by_id = {item.item_id: item for item in items}
    for aid in aids:
        if aid.item_id is None:
            if config.materials.aid_selection == "per_item":
                errors.append(
                    f"{name}: aid '{aid.aid_id}' has no item_id but aid_selection is per_item"
                )
        elif aid.item_id not in by_id:
            errors.append(
                f"{name}: aid '{aid.aid_id}' refers to item_id '{aid.item_id}', "
                f"which is not in {config.materials.problems}"
            )
        elif by_id[aid.item_id].task_type != aid.task_type:
            errors.append(
                f"{name}: aid '{aid.aid_id}' has task_type '{aid.task_type}' but item "
                f"'{aid.item_id}' has task_type '{by_id[aid.item_id].task_type}'"
            )
    # Under random_within_task an aid with an item_id is never selected, so it does not
    # count towards "this task type has aids".
    selectable = [
        aid for aid in aids if config.materials.aid_selection == "per_item" or aid.item_id is None
    ]
    have_aids = {aid.task_type for aid in selectable}
    for task_type in config.design.task_types:
        if task_type not in have_aids:
            errors.append(
                f"{name}: no aids for task_type '{task_type}'"
                + (
                    " that can be selected (under random_within_task, aids with an "
                    "item_id are never selected)"
                    if any(aid.task_type == task_type for aid in aids)
                    else ""
                )
            )
    if config.materials.aid_selection == "per_item":
        with_item_aid = {aid.item_id for aid in aids if aid.item_id is not None}
        for item in items:
            scored = not (item.is_practice or item.is_attention)
            missing = item.item_id not in with_item_aid
            if item.task_type in config.design.task_types and scored and missing:
                errors.append(
                    f"{name}: aid_selection is per_item but no aid has item_id '{item.item_id}'"
                )
            # The attention item must look like the block's other items, so it needs its own.
            if config.checks.attention_item and item.is_attention and missing:
                errors.append(
                    f"{name}: aid_selection is per_item, so the attention item "
                    f"'{item.item_id}' needs an aid with that item_id (it must look like the "
                    "other items of an aided block)"
                )
    return errors


def _check_examples(
    config: StudyConfig,
    examples: tuple[WorkedExample, ...],
    items: tuple[Item, ...] | None,
    name: str,
) -> list[str]:
    """Every task type of the design (each is aided in some cell) has exactly one example,
    and no example is, or collides with, a puzzle item."""
    errors: list[str] = []
    per_type = Counter(example.task_type for example in examples)
    for task_type in config.design.task_types:
        if per_type[task_type] == 0:
            errors.append(
                f"{name}: flow.worked_example is true but there is no worked example for "
                f"task_type '{task_type}'"
            )
        elif per_type[task_type] > 1:
            errors.append(
                f"{name}: task_type '{task_type}' has {per_type[task_type]} worked examples; "
                "exactly one is needed"
            )
    for example in examples:
        if example.task_type not in config.design.task_types:
            errors.append(
                f"{name}: example '{example.example_id}' has task_type '{example.task_type}', "
                "which is not a task type of the design"
            )
    if items is not None:
        item_ids = {item.item_id for item in items}
        prompts = {item.prompt for item in items}
        for example in examples:
            if example.example_id in item_ids:
                errors.append(
                    f"{name}: example_id '{example.example_id}' is also an item_id in "
                    f"{config.materials.problems}; example ids must be different"
                )
            if example.puzzle.prompt in prompts:
                errors.append(
                    f"{name}: example '{example.example_id}' has the same puzzle as an item in "
                    f"{config.materials.problems}; an example must not be a study puzzle"
                )
    return errors


def _launch_guard(
    config: StudyConfig,
    items: tuple[Item, ...] | None,
    aids: tuple[Aid, ...] | None,
    examples: tuple[WorkedExample, ...] | None = None,
) -> list[str]:
    """A live study must not use invented materials or the built-in consent and debrief."""
    if config.mode != "live":
        return []
    errors: list[str] = []
    texts = config.flow.step_text
    if config.flow.consent and texts.consent is None:
        errors.append(
            "launch guard: mode is live but the consent text is still the built-in default; "
            "set flow.step_text.consent to the consent wording your ethics board approved"
        )
    if texts.complete is None:
        errors.append(
            "launch guard: mode is live but the debrief text is still the built-in default; "
            "set flow.step_text.complete to your approved debrief wording"
        )
    for name in ("consent", "complete"):
        if DEMO_NOTE in (getattr(texts, name) or ""):
            errors.append(
                f"launch guard: mode is live but flow.step_text.{name} contains the "
                "demonstration note; remove it"
            )
    if items is not None and any(item.is_fake for item in items):
        errors.append(
            f"launch guard: mode is live but {config.materials.problems} contains fake "
            "items (is_fake: true); replace them with real materials"
        )
    if aids is not None and any(aid.is_fake for aid in aids):
        where = " and ".join(path for _, path in aid_libraries(config))
        errors.append(
            f"launch guard: mode is live but {where} contains fake "
            "aids (is_fake: true); replace them with real aids"
        )
    if examples is not None and any(example.is_fake for example in examples):
        errors.append(
            f"launch guard: mode is live but {config.materials.worked_examples} contains fake "
            "worked examples (is_fake: true); replace them with real ones"
        )
    return errors
