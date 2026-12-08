"""Starting before the database is ready (#55)."""

import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from api import demo_dataset, prestart
from api.main import create_app
from api.settings import Settings
from api.startup import DatabaseUnavailableError, wait_for_database
from tests.session_builders import ROOT


@pytest.fixture(autouse=True)
def loggers_on() -> None:
    """Alembic's logging setup (run by other tests) switches existing loggers off."""
    for name in ("api.startup", "api.demo_dataset", "api.prestart"):
        logging.getLogger(name).disabled = False


SECRET_URL = "postgresql://someone:hunter2secret@db.invalid:5432/ams"


class FlakyEngine:
    """Refuses `failures` connections, then works (like a database that is starting)."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.tries = 0

    def connect(self):
        self.tries += 1
        if self.tries <= self.failures:
            raise OperationalError("SELECT 1", {}, ConnectionRefusedError(SECRET_URL))
        return create_engine("sqlite://").connect()


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.pauses: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.pauses.append(seconds)
        self.now += seconds

    def monotonic(self) -> float:
        return self.now


def wait(engine, seconds: float, clock: FakeClock) -> None:
    wait_for_database(engine, seconds, sleep=clock.sleep, monotonic=clock.monotonic)


def test_a_database_that_is_up_needs_one_try() -> None:
    engine, clock = FlakyEngine(0), FakeClock()
    wait(engine, 60, clock)
    assert engine.tries == 1 and clock.pauses == []


def test_it_retries_with_growing_pauses_then_succeeds(caplog: pytest.LogCaptureFixture) -> None:
    engine, clock = FlakyEngine(5), FakeClock()
    with caplog.at_level(logging.INFO):
        wait(engine, 60, clock)
    assert engine.tries == 6
    assert clock.pauses == [1, 2, 4, 8, 10]
    text = caplog.text
    assert "not reachable yet" in text and "ConnectionRefusedError" in text
    assert "reachable after 6 tries" in text
    assert "hunter2secret" not in text and "db.invalid" not in text


def test_it_gives_up_within_the_bound_with_a_clear_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine, clock = FlakyEngine(10**6), FakeClock()
    with caplog.at_level(logging.INFO), pytest.raises(DatabaseUnavailableError) as raised:
        wait(engine, 20, clock)
    assert clock.now <= 20
    assert "did not answer within 20 seconds" in str(raised.value)
    assert "giving up" in caplog.text
    assert "hunter2secret" not in caplog.text + str(raised.value)
    assert raised.value.__cause__ is None  # the original error text stays out of the traceback


def test_an_address_that_never_answers_stays_near_the_limit() -> None:
    import time

    engine = create_engine("postgresql://u:pw@10.255.255.1:5432/ams")  # nothing answers there
    started = time.monotonic()
    with pytest.raises(DatabaseUnavailableError):
        wait_for_database(engine, 4)
    assert time.monotonic() - started < 4 + 6  # the limit plus one rounded-up connect timeout


def test_zero_seconds_tries_once() -> None:
    engine, clock = FlakyEngine(10**6), FakeClock()
    with pytest.raises(DatabaseUnavailableError):
        wait(engine, 0, clock)
    assert engine.tries == 1 and clock.pauses == []


def test_a_bad_url_is_not_waited_for() -> None:
    engine = create_engine("sqlite://")

    class Broken:
        def connect(self):
            raise ValueError("not a connection problem")

    with pytest.raises(ValueError):
        wait_for_database(Broken(), 60, sleep=lambda s: pytest.fail("slept"))
    assert engine


def missing_database_url(tmp_path: Path) -> str:
    return f"sqlite:///{tmp_path / 'no-such-folder' / 'x.db'}"  # SQLite cannot open it


def test_create_app_fails_clearly_when_the_database_never_comes(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(
        _env_file=None,
        database_url=missing_database_url(tmp_path),
        study_configs="config/strategy_demo.yaml",
        study_root=str(ROOT),
        db_wait_seconds=0,
    )
    with pytest.raises(DatabaseUnavailableError, match="did not answer"):
        create_app(settings)


def test_the_container_step_exits_one_with_one_clear_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setenv("DATABASE_URL", missing_database_url(tmp_path))
    monkeypatch.setenv("DB_WAIT_SECONDS", "0")
    with caplog.at_level(logging.INFO):
        assert prestart.main() == 1
    assert "cannot start: the database did not answer within 0 seconds" in caplog.text


def test_the_container_step_migrates_a_reachable_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'ok.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.chdir(ROOT)
    assert prestart.main() == 0
    with create_engine(url).connect() as connection:
        tables = create_engine(url).dialect.get_table_names(connection)
    assert "sessions" in tables


def test_the_dockerfile_runs_the_waiting_step_before_uvicorn() -> None:
    cmd = next(
        line
        for line in (ROOT / "api/Dockerfile").read_text().splitlines()
        if line.startswith("CMD")
    )
    assert cmd.index("python -m api.prestart") < cmd.index("uvicorn")
    assert "alembic upgrade" not in cmd  # a bare alembic call would fail without waiting


# The demo dataset loader ----------------------------------------------------------------


def fake_app(wait_seconds: float = 5) -> SimpleNamespace:
    settings = SimpleNamespace(load_demo_dataset=True, db_wait_seconds=wait_seconds)
    return SimpleNamespace(state=SimpleNamespace(settings=settings, engine=FlakyEngine(0)))


def run_load(app) -> None:
    async def go() -> None:
        task = demo_dataset.start_background_load(app)
        assert task is not None
        await task

    asyncio.run(go())


def lost(*_a):
    raise OperationalError("INSERT", {}, ConnectionRefusedError(SECRET_URL))


def test_the_loader_waits_and_tries_again_when_the_database_goes_away(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[int] = []

    def load(_app):
        calls.append(1)
        if len(calls) == 1:
            lost()
        return {"strategy_demo": 3}

    monkeypatch.setattr(demo_dataset, "load_demo_dataset", load)
    monkeypatch.setattr(demo_dataset, "wait_for_database", lambda *a, **k: None)
    with caplog.at_level(logging.INFO):
        run_load(fake_app())
    assert len(calls) == 2
    assert "lost the database (try 1 of 3)" in caplog.text
    assert "loaded the shared demo dataset" in caplog.text
    assert "hunter2secret" not in caplog.text


def test_the_loader_gives_up_after_its_tries_without_a_traceback(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(demo_dataset, "load_demo_dataset", lambda _app: (calls.append(1), lost()))
    monkeypatch.setattr(demo_dataset, "wait_for_database", lambda *a, **k: None)
    with caplog.at_level(logging.INFO):
        run_load(fake_app())
    assert len(calls) == demo_dataset.LOAD_TRIES
    assert "database unavailable" in caplog.text
    assert "Traceback" not in caplog.text and "hunter2secret" not in caplog.text


def test_the_loader_stops_when_the_database_stays_away(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def never(*_a, **_k):
        raise DatabaseUnavailableError("gone")

    monkeypatch.setattr(demo_dataset, "load_demo_dataset", lambda _app: lost())
    monkeypatch.setattr(demo_dataset, "wait_for_database", never)
    with caplog.at_level(logging.INFO):
        run_load(fake_app())
    assert "database unavailable" in caplog.text


@pytest.mark.parametrize("url", ["notaurl", "nosuchdialect://u:hunter2secret@h/db"])
def test_a_bad_database_url_names_the_setting_and_hides_the_value(url: str) -> None:
    from api.db import DatabaseUrlError, make_engine

    with pytest.raises(DatabaseUrlError) as caught:
        make_engine(url)
    text = str(caught.value)
    assert "DATABASE_URL" in text and "hunter2secret" not in text and url not in text
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_a_bad_study_configs_error_names_the_setting(tmp_path: Path) -> None:
    from api.studies import StudyLoadError, load_studies

    settings = Settings(
        _env_file=None,
        database_url="sqlite://",
        study_configs="config/missing.yaml",
        study_root=str(ROOT),
    )
    with pytest.raises(StudyLoadError, match="STUDY_CONFIGS"):
        load_studies(settings, create_engine("sqlite://"))
