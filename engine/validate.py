"""Cross-file validation of a study: the config plus the files it points to.

`load_config` (engine/config.py) checks one YAML file on its own. `validate_study` goes
further and opens the materials and aid library to check that they agree with the config
and with each other. It also holds the launch guard: a live study must not use fake
materials. It reads files by path only; there is no web, database or network code here.

Paths in the config (`materials.problems`, `materials.aid_library`) are relative to the
repo root. By default the root is the current directory; callers may pass another `root`.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from engine.aids import Aid, load_aids
from engine.config import ConfigError, StudyConfig, config_hash, load_config
from engine.materials import Item, MaterialsError, load_items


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

    errors: list[str] = []
    items = _load_or_report(load_items, root_dir / config.materials.problems, errors)
    aids: tuple[Aid, ...] | None = None
    aid_path = None
    if config.materials.aid_library is not None:
        aid_path = root_dir / config.materials.aid_library
        aids = _load_or_report(load_aids, aid_path, errors)
    else:
        warnings = [*warnings, f"{config_path}: no aid_library, so no block can be aided"]

    if items is not None:
        errors += _check_items(config, items, config.materials.problems)
    if items is not None and aids is not None:
        errors += _check_aids(config, items, aids, config.materials.aid_library or "")
    errors += _launch_guard(config, items, aids)
    return ValidationReport(config.study_id, config_hash(config), tuple(errors), tuple(warnings))


def _load_or_report(loader, path: Path, errors: list[str]):
    try:
        return loader(path)
    except MaterialsError as exc:
        errors.extend(str(exc).splitlines())
        return None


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
    if sum(item.is_practice for item in items) < config.practice_items:
        errors.append(
            f"{name}: practice_items is {config.practice_items} but the file has "
            f"{sum(item.is_practice for item in items)} practice items"
        )
    return errors


def _check_aids(
    config: StudyConfig, items: tuple[Item, ...], aids: tuple[Aid, ...], name: str
) -> list[str]:
    errors: list[str] = []
    item_ids = {item.item_id for item in items}
    for aid in aids:
        if aid.item_id is not None and aid.item_id not in item_ids:
            errors.append(
                f"{name}: aid '{aid.aid_id}' refers to item_id '{aid.item_id}', "
                f"which is not in {config.materials.problems}"
            )
    have_aids = {aid.task_type for aid in aids}
    for task_type in config.design.task_types:
        if task_type not in have_aids:
            errors.append(f"{name}: no aids for task_type '{task_type}'")
    if config.materials.aid_selection == "per_item":
        hinted = {aid.item_id for aid in aids if aid.item_id is not None}
        for item in items:
            scored = not (item.is_practice or item.is_attention)
            missing = item.item_id not in hinted
            if item.task_type in config.design.task_types and scored and missing:
                errors.append(
                    f"{name}: aid_selection is per_item but no aid has item_id '{item.item_id}'"
                )
    return errors


def _launch_guard(
    config: StudyConfig, items: tuple[Item, ...] | None, aids: tuple[Aid, ...] | None
) -> list[str]:
    """A live study must not use invented materials."""
    if config.mode != "live":
        return []
    errors: list[str] = []
    if items is not None and any(item.is_fake for item in items):
        errors.append(
            f"launch guard: mode is live but {config.materials.problems} contains fake "
            "items (is_fake: true); replace them with real materials"
        )
    if aids is not None and any(aid.is_fake for aid in aids):
        errors.append(
            f"launch guard: mode is live but {config.materials.aid_library} contains fake "
            "aids (is_fake: true); replace them with real aids"
        )
    return errors
