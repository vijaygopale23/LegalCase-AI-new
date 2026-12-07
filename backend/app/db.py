from collections.abc import Iterator
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import Request
from sqlalchemy import DateTime, Engine, URL, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.types import TypeDecorator

from .config import Settings


def utc_now() -> datetime:
    return datetime.now(UTC)


class UtcTimestamp(TypeDecorator):
    """Store UTC in SQLite and restore the timezone when reading."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return value.astimezone(UTC).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value, dialect):
        return value.replace(tzinfo=UTC) if value is not None else None


class Base(DeclarativeBase):
    pass


class Record:
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    created_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now)


def make_engine(settings: Settings) -> Engine:
    settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    settings.private_storage_path.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(settings.database_path)), connect_args={"timeout": 30})

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine, expire_on_commit=False) as database:
        database.info["question_weights"] = request.app.state.settings.question_weights
        yield database
