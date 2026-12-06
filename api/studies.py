"""Load the configured studies at startup: validate, then register them in the database.

`STUDY_CONFIGS` lists config files. Each is checked with `validate_study` (config, materials,
aids and the launch guard); if any has errors the app refuses to start, so a broken study
never serves a participant. Valid configs are registered as `studies` rows (one per study id
and config hash; the same config again reuses its row).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from api import repository as repo
from api.settings import Settings
from engine.config import StudyConfig, load_config
from engine.design import Cell, build_cells
from engine.validate import validate_study


class StudyLoadError(RuntimeError):
    """A configured study is invalid (or listed twice). The app does not start."""


@dataclass(frozen=True)
class LoadedStudy:
    config: StudyConfig
    cells: tuple[Cell, ...]
    study_pk: int  # primary key of the study row (the counter belongs to it)


def load_studies(settings: Settings, engine: Engine) -> dict[str, LoadedStudy]:
    """Validate every configured study and register it. Returns them by study id."""
    root = Path(settings.study_root)
    configs: list[StudyConfig] = []
    problems: list[str] = []
    for name in settings.study_config_list:
        path = root / name
        report = validate_study(path, root)
        if not report.ok:
            problems.append(f"{name}:\n  " + "\n  ".join(report.errors))
            continue
        config, _warnings = load_config(path)
        configs.append(config)
    seen: set[str] = set()
    for config in configs:
        if config.study_id in seen:
            problems.append(f"study_id {config.study_id!r} is listed more than once")
        seen.add(config.study_id)
    if problems:
        raise StudyLoadError("cannot start, invalid study config:\n" + "\n".join(problems))

    loaded: dict[str, LoadedStudy] = {}
    with Session(engine) as db, db.begin():
        for config in configs:
            row = repo.create_study(db, config, root=root, now=datetime.now(UTC))
            loaded[config.study_id] = LoadedStudy(config, build_cells(config), row.id)
    return loaded
