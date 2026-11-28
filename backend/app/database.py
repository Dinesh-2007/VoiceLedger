"""SQLAlchemy engine, session factory and SQLite safety settings."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


url = config.database_url()
_connect_args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
engine = create_engine(url, connect_args=_connect_args, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False, future=True)


if url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _connection_record):  # pragma: no cover - driver hook
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    from . import models  # noqa: F401  (register metadata)

    schema = inspect(engine)
    existing = set(schema.get_table_names())
    if "shop_profile" in existing:
        raise RuntimeError("Legacy VoiceLedger database detected. Preserve it and configure a new database before upgrading.")
    migration = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    if "alembic_version" not in existing and existing:
        compatible = all(
            table.name in existing and set(table.columns.keys()) == {column["name"] for column in schema.get_columns(table.name)}
            for table in Base.metadata.tables.values()
        )
        if not compatible:
            raise RuntimeError("Unsupported unversioned database. Keep a backup and use a fresh database.")
        command.stamp(migration, "0001")
    command.upgrade(migration, "head")
