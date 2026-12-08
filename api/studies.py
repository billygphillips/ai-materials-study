"""Load the configured studies at startup: validate, then register them in the database.

`STUDY_CONFIGS` lists config files. Each is checked with `validate_study` (config, materials,
aids and the launch guard); if any has errors the app refuses to start, so a broken study
never serves a participant. Valid configs are registered as `studies` rows (one per study id
and config hash; the same config again reuses its row).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session

from api import repository as repo
from api.settings import Settings
from engine.allowlist import read_allowlist
from engine.config import StudyConfig, load_config
from engine.design import Cell, build_cells
from engine.study_materials import MaterialsCache, StudyMaterials, load_study_materials
from engine.validate import validate_study

logger = logging.getLogger(__name__)


class StudyLoadError(RuntimeError):
    """A configured study is invalid (or listed twice). The app does not start."""


@dataclass(frozen=True)
class LoadedStudy:
    config: StudyConfig
    cells: tuple[Cell, ...]
    study_pk: int  # primary key of the study row (the counter belongs to it)
    # The allowed participant ids (from the config or its allowlist file); None: open study.
    # A set, so a lookup takes about the same time for a short and a long list.
    allowed_ids: frozenset[str] | None = None
    # The study's problems, aid libraries and worked examples, read and parsed once at startup
    # (keyed by file hash), so a session start reads no file while it holds the counter lock.
    # None only for a LoadedStudy built by hand without it (then `make_state` reads the files).
    materials: StudyMaterials | None = None


def load_studies(settings: Settings, engine: Engine) -> dict[str, LoadedStudy]:
    """Validate every configured study and register it. Returns them by study id."""
    root = Path(settings.study_root)
    configs: list[StudyConfig] = []
    problems: list[str] = []
    for name in settings.study_config_list:
        path = root / name
        report = validate_study(path, root)
        if not report.ok:
            # One log line per problem, naming the study, so a refused launch (for example a
            # live study with invented materials) is visible in the server log line by line.
            for error in report.errors:
                logger.error("study %s not loaded, app will not start: %s", name, error)
            problems.append(f"{name}:\n  " + "\n  ".join(report.errors))
            continue
        config, _warnings = load_config(path)
        configs.append(config)
    seen: set[str] = set()
    for config in configs:
        if config.study_id in seen:
            problem = f"study_id {config.study_id!r} is listed more than once"
            logger.error("study not loaded, app will not start: %s", problem)
            problems.append(problem)
        seen.add(config.study_id)
    if problems:
        raise StudyLoadError(
            "cannot start, invalid study config (STUDY_CONFIGS):\n" + "\n".join(problems)
        )

    # The launch guard (run by validate_study above) has already refused a `mode: live` study
    # that still uses the built-in consent or debrief text (#83).
    loaded: dict[str, LoadedStudy] = {}
    cache = MaterialsCache()  # studies that share a file share its parsed copy
    all_materials = {c.study_id: load_study_materials(c, root, cache) for c in configs}
    with Session(engine) as db, db.begin():
        for config in configs:
            row = repo.create_study(db, config, root=root, now=datetime.now(UTC))
            loaded[config.study_id] = LoadedStudy(
                config,
                build_cells(config),
                row.id,
                read_allowlist(config, root),
                all_materials[config.study_id],
            )
    return loaded
