"""Database engine creation. Models and sessions come later."""

from sqlalchemy import Engine, create_engine


def make_engine(database_url: str) -> Engine:
    # pool_pre_ping checks a connection is alive before using it, so a restarted
    # database does not cause one failed request.
    return create_engine(database_url, pool_pre_ping=True)
