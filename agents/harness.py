"""Run scripted bots against a private API on SQLite, check what the quality rules saw, and
build the shared demo dataset.

Nothing here touches a deployed database. `make_app` builds the real FastAPI app on a SQLite
file (made with the real migrations) and `run_batch` drives bots through it with a `TestClient`,
so a batch of bots takes a second or two. `build_demo_dataset` fills a fresh SQLite file with
simulated participants (analysis/simulate.py) and bot runs, for the demo copy; it refuses a
database that is not SQLite, already holds sessions, or a study that is `mode: live`.
"""

from __future__ import annotations

import os
import random
import secrets
import sqlite3
import sys
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from agents.scripted_bots import BOT_KINDS, BotKind, BotRun, VirtualClock, run_bot
from analysis.simulate import PARTICIPANT_TYPE, SimParams, simulate_file
from api import repository as repo
from api.models import Study, StudySession
from api.settings import Settings
from engine.config import load_config
from engine.quality import apply_exclusions

# Starlette warns (once, on import) that its TestClient will want `httpx2`. The bots only use it
# as an in-process client, and the warning would fill the API log when the demo dataset loads.
with warnings.catch_warnings():
    warnings.filterwarnings("ignore", message=".*starlette.testclient.*")
    from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
DEMO_CONFIGS = ("config/strategy_demo.yaml", "config/hints_demo.yaml")


class DemoDatasetError(RuntimeError):
    """The demo dataset builder refused (wrong database, not empty, live study)."""


class AllowAll:
    """A start limiter that never refuses: one process starting many bots would hit the
    per-address limits meant for the public."""

    def allow(self, key: str, limit: int, now: float | None = None) -> bool:  # noqa: ARG002
        return True


def _create_app(settings: Settings, clock, session_seed):  # noqa: ANN001, ANN202
    """`api.main.create_app`, imported without side effects on any real database.

    Importing `api.main` for the first time builds the module-level `app` from the environment.
    If the shell points DATABASE_URL (and STUDY_CONFIGS) at a deployed database, that import
    would register studies in it. So a first import (the command line) happens with throwaway
    values, then they are put back. Inside the running API the module is already imported, so
    nothing in the environment is touched (another thread could see it)."""
    if "api.main" not in sys.modules:
        saved = {k: os.environ.get(k) for k in ("DATABASE_URL", "STUDY_CONFIGS")}
        os.environ["DATABASE_URL"], os.environ["STUDY_CONFIGS"] = "sqlite://", ""
        try:
            import api.main  # noqa: F401
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
    from api.main import create_app

    return create_app(settings, clock=clock, session_seed=session_seed)


def migrate(database_url: str) -> None:
    """Create or update the database schema with the real migrations. The URL is passed to
    Alembic directly (api/migrations/env.py), not through the environment."""
    config = Config()
    config.set_main_option("script_location", str(ROOT / "api" / "migrations"))
    config.attributes["database_url"] = database_url
    command.upgrade(config, "head")


@dataclass
class BotApi:
    """A private API with a virtual clock, a client and the agent token that opens it."""

    app: object
    client: TestClient
    clock: VirtualClock
    agent_token: str


def make_app(
    database_url: str,
    *,
    configs: Sequence[str] = DEMO_CONFIGS,
    study_root: str | Path = ROOT,
    agent_token: str | None = None,
    unlimited_starts: bool = False,
    clock_start: datetime | None = None,
    session_seed: Callable[[], int] | None = None,
) -> BotApi:
    """The real app on `database_url` (migrated), with a virtual clock and an agent token.

    The token is random unless given. `unlimited_starts` lifts the per-address start limit
    (for the demo dataset, where one process starts every session). `clock_start` and
    `session_seed` make the times and the server's random session seeds repeatable."""
    migrate(database_url)
    token = agent_token or secrets.token_urlsafe(32)
    clock = VirtualClock(clock_start or datetime.now(UTC))
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        study_configs=",".join(configs),
        study_root=str(study_root),
        agent_token=token,
        load_demo_dataset=False,  # the builder fills this database itself
        # Not the deployment's mode: the bots have no proxy header, so `header` would log a
        # warning and use up the one-warning-per-process flag real visitors rely on.
        client_ip_mode="direct",
    )
    app = _create_app(settings, clock.now, session_seed)
    if unlimited_starts:
        app.state.start_limiter = AllowAll()
    return BotApi(app=app, client=TestClient(app), clock=clock, agent_token=token)


def run_batch(
    api: BotApi, study_id: str, counts: dict[BotKind, int], *, seed: int = 1
) -> list[BotRun]:
    """Run `counts[kind]` bots of each kind, in a fixed order, through the API."""
    runs: list[BotRun] = []
    config = api.app.state.studies[study_id].config  # type: ignore[attr-defined]
    comprehension = {q.id: q.answer for q in config.flow.comprehension_check.questions}
    for kind in BOT_KINDS:
        for index in range(counts.get(kind, 0)):
            runs.append(
                run_bot(
                    api.client,
                    study_id,
                    kind,
                    index=index,
                    seed=seed,
                    clock=api.clock,
                    agent_token=api.agent_token,
                    comprehension=comprehension,
                )
            )
    return runs


# What the quality rules saw -------------------------------------------------------------


@dataclass(frozen=True)
class SessionReport:
    participant_id: str
    participant_type: str  # the label: bot, human_demo, simulated ...
    status: str
    flags: tuple[str, ...]
    bot_flag_score: int
    excluded: bool
    reasons: tuple[str, ...]


def session_reports(api: BotApi, study_id: str) -> list[SessionReport]:
    """The engine's quality flags and exclusion verdict for every stored session of a study.

    Read from the database the API wrote, so it shows what a researcher would see."""
    with Session(api.app.state.engine) as db:  # type: ignore[attr-defined]
        rows = list(
            db.scalars(
                select(StudySession)
                .where(StudySession.study_id == study_id)
                .order_by(StudySession.created_at, StudySession.id)
            )
        )
        states = [repo.session_state(row) for row in rows]
    reports: list[SessionReport] = []
    by_hash: dict[str, list[int]] = {}
    for i, state in enumerate(states):
        by_hash.setdefault(state.config_hash, []).append(i)
    results = [None] * len(rows)
    for positions in by_hash.values():
        for pos, verdict in zip(
            positions, apply_exclusions([states[p] for p in positions]), strict=True
        ):
            results[pos] = verdict
    for row, verdict in zip(rows, results, strict=True):
        assert verdict is not None
        reports.append(
            SessionReport(
                participant_id=row.participant_id,
                participant_type=row.participant_type,
                status=row.status,
                flags=tuple(f.name for f in verdict.quality.flags),
                bot_flag_score=verdict.quality.bot_flag_score,
                excluded=verdict.excluded,
                reasons=tuple(r.split(":")[0] for r in verdict.reasons),
            )
        )
    return reports


# The shared demo dataset ----------------------------------------------------------------

# Behaviour shares for the simulated people: mostly careful, a few of each careless kind.
DEMO_SIM = {"inattentive": 0.08, "too_fast": 0.05, "quitting": 0.08, "undeclared_bot": 0.04}
DEMO_BOTS_PER_KIND = 3
DEMO_CLOCK_START = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)  # fixed, so two builds match


def _holds_sessions(database_url: str) -> bool:
    """True if the SQLite file exists and has sessions. Read-only: never creates or changes it.

    Raises `DemoDatasetError` for a file that is not a SQLite database at all."""
    name = make_url(database_url).database
    if not name or name == ":memory:" or not Path(name).exists():
        return False
    connection = sqlite3.connect(f"file:{name}?mode=ro", uri=True)
    try:
        has_table = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sessions'"
        ).fetchone()
        return bool(has_table and connection.execute("SELECT 1 FROM sessions LIMIT 1").fetchone())
    except sqlite3.DatabaseError:
        # Not a database we understand (a text file, a damaged file): do not touch it.
        raise DemoDatasetError(
            f"{name} is not an empty SQLite database (it cannot be read as one); "
            "use a new, empty file"
        ) from None
    finally:
        connection.close()


def build_demo_dataset(
    database_url: str,
    *,
    configs: Sequence[str] = DEMO_CONFIGS,
    study_root: str | Path = ROOT,
    seed: int = 1,
    n_simulated: int = 60,
    bots_per_kind: int = DEMO_BOTS_PER_KIND,
) -> dict[str, dict[str, int]]:
    """Fill an empty SQLite database with simulated people and bot runs for each study.

    Per study: `n_simulated` simulated participants (labelled `simulated`), and
    `bots_per_kind` bots of each kind through the real API (declared ones as `bot`, the
    undeclared ones as `human_demo`, so only the quality flags tell them apart). Returns the
    number of sessions per participant type for each study. Raises `DemoDatasetError` before
    writing anything if the database is not SQLite, is not empty, or a study is live.
    """
    if not database_url.startswith("sqlite"):
        raise DemoDatasetError(
            "refusing a database that is not SQLite: the demo dataset is built into a fresh "
            "file, never into a deployed database"
        )
    for name in configs:
        config, _ = load_config(Path(study_root) / name)
        if config.mode != "demo":
            raise DemoDatasetError(f"{name} is mode: {config.mode}; the demo dataset is demo only")
    # Refuse a used file before anything touches it: migrating or registering studies would
    # already change it.
    if _holds_sessions(database_url):
        raise DemoDatasetError("the database already holds sessions; use a new, empty file")
    seeds = random.Random(seed)
    api = make_app(
        database_url,
        configs=configs,
        study_root=study_root,
        unlimited_starts=True,
        clock_start=DEMO_CLOCK_START,
        session_seed=lambda: seeds.getrandbits(62),
    )

    for name in configs:
        config, _ = load_config(Path(study_root) / name)
        simulation = simulate_file(
            Path(study_root) / name,
            SimParams(n=n_simulated, seed=seed, **DEMO_SIM),
            root=study_root,
        )
        loaded = api.app.state.studies[config.study_id]  # type: ignore[attr-defined]
        with Session(api.app.state.engine) as db, db.begin():  # type: ignore[attr-defined]
            study = db.get(Study, loaded.study_pk)
            assert study is not None
            for record in simulation.records:
                repo.create_session(
                    db,
                    study,
                    record.state,
                    participant_id=record.participant_id,
                    experiment_id="simulated-demo",
                    participant_type=PARTICIPANT_TYPE,
                    now=record.state.started_at,
                )
        run_batch(
            api,
            config.study_id,
            dict.fromkeys(BOT_KINDS, bots_per_kind),
            seed=seed,
        )

    # Mark every session of the dataset, so the demo cleanup never deletes it (the undeclared
    # bots are stored as `human_demo`, like a visitor).
    with Session(api.app.state.engine) as db, db.begin():  # type: ignore[attr-defined]
        db.execute(update(StudySession).values(shared_dataset=True))

    summary: dict[str, dict[str, int]] = {}
    for name in configs:
        study_id = load_config(Path(study_root) / name)[0].study_id
        counts: dict[str, int] = {}
        for report in session_reports(api, study_id):
            counts[report.participant_type] = counts.get(report.participant_type, 0) + 1
        summary[study_id] = counts
    api.app.state.engine.dispose()  # type: ignore[attr-defined]  # close the file handle
    return summary
