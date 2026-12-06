"""Database engine creation."""

from sqlalchemy import Engine, create_engine, event


def make_engine(database_url: str) -> Engine:
    # pool_pre_ping checks a connection is alive before using it, so a restarted
    # database does not cause one failed request.
    # hide_parameters keeps bound values (the frozen state with answer keys, token hashes)
    # out of error messages and logs.
    engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)
    if engine.dialect.name == "sqlite":
        # SQLite ignores foreign keys unless asked on every connection. Turning them on
        # here (not only in tests) makes SQLite enforce the same rules as Postgres.
        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record) -> None:  # noqa: ANN001
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine
