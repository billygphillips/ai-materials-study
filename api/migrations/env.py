from logging.config import fileConfig

from alembic import context

from api.db import make_engine
from api.models import Base
from api.settings import Settings

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The tables, for `alembic revision --autogenerate` (and the schema-matches-models test).
target_metadata = Base.metadata

# The database URL comes from the same settings as the app, not from alembic.ini, unless the
# caller passes one in `config.attributes` (agents/harness.py does, so the process environment
# is never changed while the API runs).
database_url = config.attributes.get("database_url") or Settings().database_url

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = make_engine(database_url)

    with connectable.connect() as connection:
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:
            # SQLite cannot alter some things in place (a check constraint), so Alembic's batch
            # mode rebuilds the table: copy, DROP TABLE, rename. With foreign keys on (db.py
            # turns them on) the DROP is refused while other tables point at it. The setting
            # only takes effect outside a transaction, so it is switched here, before the
            # migration's transaction starts, and back on afterwards.
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata)

        try:
            with context.begin_transaction():
                context.run_migrations()
        finally:
            if sqlite:
                connection.commit()
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
