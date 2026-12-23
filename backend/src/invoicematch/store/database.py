from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session


def connect(url: str) -> Engine:
    if not url.startswith("sqlite"):
        return create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=3)
    engine = create_engine(url, connect_args={"isolation_level": None})
    event.listen(engine, "connect", enforce_foreign_keys)
    event.listen(engine, "begin", take_write_lock)
    return engine


def enforce_foreign_keys(connection, _record) -> None:
    connection.execute("PRAGMA foreign_keys = ON")


def take_write_lock(connection) -> None:
    connection.exec_driver_sql("BEGIN IMMEDIATE")


@contextmanager
def transaction(engine: Engine) -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        yield session
