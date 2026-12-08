"""The container's first step: wait for the database, then apply the migrations.

Run as `python -m api.prestart` before uvicorn (api/Dockerfile). Exit code 0: the schema is
up to date. Exit code 1: the database did not answer in time (one clear line, no traceback,
no connection string) or a migration failed (alembic's own message). The wait is bounded by
`DB_WAIT_SECONDS`.
"""

from __future__ import annotations

import logging
import sys

from alembic import command
from alembic.config import Config

from api.db import DatabaseUrlError, make_engine
from api.settings import Settings
from api.startup import DatabaseUnavailableError, wait_for_database

logger = logging.getLogger("api.prestart")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    try:
        engine = make_engine(settings.database_url)
    except DatabaseUrlError as exc:
        logger.error("cannot start: %s", exc)
        return 1
    try:
        wait_for_database(engine, settings.db_wait_seconds)
    except DatabaseUnavailableError as exc:
        logger.error("cannot start: %s", exc)
        return 1
    finally:
        engine.dispose()
    command.upgrade(Config("alembic.ini"), "head")
    return 0


if __name__ == "__main__":
    sys.exit(main())
