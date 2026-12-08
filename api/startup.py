"""Starting before the database is ready (issue #55).

On a hosting platform the API container and the database can start at the same moment, and
the database often needs a few more seconds. Without a wait, `alembic upgrade head` or the
first query fails with a long traceback and the container restarts. `wait_for_database` tries
again, with growing pauses, for a bounded time, and logs one short line per try. The log line
names only the kind of error, never the error text, because that text can contain the
connection string (user, host, sometimes password).

Two places use it: `create_app` (before it loads the studies) and `python -m api.prestart`
(the container command: wait, run the migrations, then start uvicorn).
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import NullPool

logger = logging.getLogger(__name__)

# Pauses between tries: 1, 2, 4, 8 s, then 10 s each, until the time is used up.
FIRST_PAUSE_SECONDS = 1.0
MAX_PAUSE_SECONDS = 10.0
# One try never waits longer than this to connect, so an address that does not answer at all
# (a packet sent into the void) cannot hold the wait for the operating system's own timeout.
MAX_CONNECT_SECONDS = 10.0


def _try_connect(engine: Engine, timeout: float) -> None:
    """One `SELECT 1`. For Postgres, a throwaway engine with a connect timeout (libpq rounds it
    up to whole seconds, at least 2) so one try cannot outlast the deadline by much. Other
    databases (SQLite in tests) and test doubles without a URL use the engine as it is."""
    url = getattr(engine, "url", None)
    if url is None or not url.get_backend_name().startswith("postgres"):
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return
    probe = create_engine(
        url,
        poolclass=NullPool,
        hide_parameters=True,
        connect_args={"connect_timeout": max(1, math.ceil(timeout))},
    )
    try:
        with probe.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        probe.dispose()


class DatabaseUnavailableError(RuntimeError):
    """The database did not answer within the allowed time. The message is safe to print."""


def wait_for_database(
    engine: Engine,
    max_seconds: float,
    *,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> None:
    """Return once `SELECT 1` works. Raise `DatabaseUnavailableError` after `max_seconds`.

    Only a connection problem (`OperationalError`: refused, timed out, still starting up) is
    retried; a bad URL or a missing driver fails at once because waiting cannot fix it.
    `max_seconds` of 0 tries once. `sleep` and `monotonic` can be replaced by tests."""
    started = monotonic()
    pause = FIRST_PAUSE_SECONDS
    attempt = 0
    while True:
        attempt += 1
        try:
            remaining = max_seconds - (monotonic() - started)
            _try_connect(engine, min(MAX_CONNECT_SECONDS, max(remaining, 1.0)))
        except OperationalError as exc:
            elapsed = monotonic() - started
            kind = type(exc.orig).__name__ if exc.orig is not None else type(exc).__name__
            if elapsed >= max_seconds:
                logger.error(
                    "the database is not reachable (%s) after %d tries over %.0f s: giving up",
                    kind,
                    attempt,
                    elapsed,
                )
                raise DatabaseUnavailableError(
                    f"the database did not answer within {max_seconds:.0f} seconds "
                    "(check DATABASE_URL and that the database is running; see docs/deploy.md)"
                ) from None
            logger.warning(
                "the database is not reachable yet (%s), try %d: trying again in %.0f s",
                kind,
                attempt,
                pause,
            )
            sleep(min(pause, max_seconds - elapsed))  # never past the deadline
            pause = min(pause * 2, MAX_PAUSE_SECONDS)
            continue
        if attempt > 1:
            logger.warning("the database is reachable after %d tries", attempt)
        return
