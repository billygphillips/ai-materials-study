"""Database engine creation."""

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.exc import ArgumentError, NoSuchModuleError


class DatabaseUrlError(ValueError):
    """The database URL cannot be parsed. The message names the setting, never the value."""



def make_engine(database_url: str) -> Engine:
    # pool_pre_ping checks a connection is alive before using it, so a restarted
    # database does not cause one failed request.
    # hide_parameters keeps bound values (the frozen state with answer keys, token hashes)
    # out of error messages and logs.
    try:
        engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)
    except (ArgumentError, NoSuchModuleError, ValueError) as exc:
        # SQLAlchemy's own message does not say which setting is wrong, and the URL may hold
        # a password, so name the setting and the kind of problem and leave the value out.
        # `from None`: the original error is not chained into the log.
        raise DatabaseUrlError(
            f"DATABASE_URL is not a valid database URL ({type(exc).__name__}); "
            "expected something like postgresql+psycopg://user:password@host:5432/name "
            "(the value is not shown because it may contain the password)"
        ) from None
    if engine.dialect.name == "sqlite":
        # SQLite ignores foreign keys unless asked on every connection. Turning them on
        # here (not only in tests) makes SQLite enforce the same rules as Postgres.
        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record) -> None:  # noqa: ANN001
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine
