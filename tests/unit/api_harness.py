"""The API on an in-memory SQLite, a dict for Redis and a list for the queue.

The repositories' own statements run; only what SQLite lacks is replaced (the column defaults that
call PostgreSQL functions, and row locks, which SQLite ignores). PostgreSQL itself is the db tier's.
"""

from __future__ import annotations

import contextlib
import hashlib
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any, cast

from fastapi.testclient import TestClient
from limits.aio.storage import MemoryStorage
from sqlalchemy import (
    Column,
    Engine,
    Table,
    UniqueConstraint,
    create_engine,
    event,
    insert,
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from openpapers.auth.limits import ServiceLimits
from openpapers.auth.local import LoginLimits, hash_password
from openpapers.db.models import (
    Base,
    Blob,
    Document,
    DocumentVersion,
    Page,
    Person,
    Source,
    Team,
    TeamMember,
)
from openpapers.main import create_app
from openpapers.queue import QueueUnavailable
from openpapers.repos import shares
from openpapers.resources import Resources
from openpapers.settings import Settings

PASSWORD = "correct horse battery"
_NOW = "(strftime('%Y-%m-%d %H:%M:%f000', 'now'))"


def _default(column: Column[Any]) -> str:
    if column.name == "public_id":
        return " DEFAULT (lower(hex(randomblob(16))))"
    given = column.server_default
    if given is None or column.computed is not None:
        return ""
    value = cast("Any", given).arg
    if isinstance(value, str):
        return f" DEFAULT '{value}'"
    rendered = str(value)
    return f" DEFAULT {_NOW}" if rendered == "now()" else f" DEFAULT {rendered}"


def _create_table(table: Table) -> str:
    keys = [column.name for column in table.primary_key]
    parts = []
    for column in table.columns:
        if keys == ["id"] and column.name == "id":
            parts.append("id INTEGER PRIMARY KEY")
            continue
        nullable = column.nullable or column.computed is not None
        parts.append(f"{column.name}{'' if nullable else ' NOT NULL'}{_default(column)}")
    if keys != ["id"]:
        parts.append(f"PRIMARY KEY ({', '.join(keys)})")
    parts += [
        f"UNIQUE ({', '.join(column.name for column in constraint.columns)})"
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    parts += [f"UNIQUE ({column.name})" for column in table.columns if column.unique]
    for key in table.foreign_keys:
        ondelete = f" ON DELETE {key.ondelete}" if key.ondelete else ""
        target = f"{key.column.table.name} ({key.column.name})"
        parts.append(f"FOREIGN KEY ({key.parent.name}) REFERENCES {target}{ondelete}")
    return f"CREATE TABLE {table.name} ({', '.join(parts)})"


def _enforce_foreign_keys(connection: Any, _record: object) -> None:
    # The pragma does nothing inside a transaction, which autocommit=False has always open.
    connection.autocommit = True
    connection.execute("PRAGMA foreign_keys=ON")
    connection.autocommit = False
    # PostgreSQL's, for the statement that raises a transaction's limit.
    connection.create_function("set_config", 3, lambda _name, value, _local: value)
    # And those of the years' steps: GREATEST skips NULLs, MAKE_DATE gives an ISO date.
    connection.create_function(
        "greatest", -1, lambda *values: max((v for v in values if v is not None), default=None)
    )
    connection.create_function("make_date", 3, lambda y, m, d: f"{y:04d}-{m:02d}-{d:02d}")


def database() -> Engine:
    """A fresh database with the seeds of ``0001_initial``."""
    # The pysqlite transaction control SQLAlchemy documents for SAVEPOINT on Python 3.12.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False, "autocommit": False},
        poolclass=StaticPool,
    )
    event.listen(engine, "connect", _enforce_foreign_keys)
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            connection.execute(text(_create_table(table)))
        connection.execute(insert(Team).values([{"key": "family", "name": "Family"}]))
        connection.execute(insert(Team).values([{"key": "kids", "name": "Kids"}]))
        connection.execute(insert(Source).values(kind="upload", name="Uploads"))
    return engine


class SyncSession:
    """The part of ``AsyncSession`` the API uses, on a synchronous session."""

    def __init__(self, engine: Engine) -> None:
        self._session = Session(engine, expire_on_commit=False)

    async def execute(self, statement: Any) -> Any:
        return self._session.execute(statement)

    async def run_sync(self, run: Any) -> Any:
        return run(self._session)

    async def commit(self) -> None:
        self._session.commit()

    async def rollback(self) -> None:
        self._session.rollback()

    @contextlib.asynccontextmanager
    async def begin_nested(self) -> AsyncIterator[None]:
        with self._session.begin_nested():
            yield

    def close(self) -> None:
        self._session.close()


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def set(self, name: str, value: str, ex: int) -> None:
        self.values[name] = value

    async def get(self, name: str) -> str | None:
        return self.values.get(name)

    async def delete(self, name: str) -> None:
        self.values.pop(name, None)


class FakeQueue:
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any], str]] = []
        self.down = False

    async def send(self, name: str, kwargs: dict[str, Any], *, queue: str) -> None:
        if self.down:
            raise QueueUnavailable("ConnectionError")
        self.sent.append((name, kwargs, queue))


class Harness:
    """One app with its database, store, Redis and queue."""

    def __init__(self, store: Path, **settings: Any) -> None:
        self.engine = database()
        self.redis = FakeRedis()
        self.queue = FakeQueue()
        self.settings = Settings(
            store_dir=store,
            session_secret="session-secret",
            cursor_secret="cursor-secret",
            link_secret="link-secret",
            # Never the weights of the host that runs the tests.
            models_dir=store / "no-models",
            **settings,
        )

        @contextlib.asynccontextmanager
        async def sessions() -> AsyncIterator[AsyncSession]:
            session = SyncSession(self.engine)
            try:
                yield cast("AsyncSession", session)
            finally:
                session.close()

        storage = MemoryStorage()
        self.resources = Resources(
            self.settings,
            sessions,
            self.redis,
            self.queue,
            LoginLimits(storage),
            ServiceLimits(storage),
        )
        self.app = create_app(resources=self.resources)

    def person(
        self, login: str, role: str = "member", *, team: str | None = "family"
    ) -> tuple[int, uuid.UUID]:
        """An account, in a team."""
        with self.engine.begin() as connection:
            key, public_id = connection.execute(
                insert(Person)
                .values(
                    subject=f"local:{login}",
                    display_name=login.title(),
                    role=role,
                    password_argon2=hash_password(PASSWORD),
                )
                .returning(Person.id, Person.public_id)
            ).one()
            if team:
                connection.execute(
                    insert(TeamMember).values(
                        team_id=select(Team.id).where(Team.key == team).scalar_subquery(),
                        person_id=key,
                    )
                )
        return key, public_id

    def sign_in(self, client: TestClient, login: str) -> dict[str, str]:
        """The headers of a signed-in person."""
        answer = client.post("/v1/session", json={"login": login, "password": PASSWORD})
        assert answer.status_code == 200, answer.text
        return {"authorization": f"Bearer {answer.json()['token']}"}

    def document(
        self,
        owner: int,
        *,
        visibility: str = "private",
        content: bytes = b"%PDF-1.7 synthetic",
        filename: str = "invoice.pdf",
        pages: int = 0,
    ) -> tuple[int, uuid.UUID]:
        """A stored, processed document with its readers."""
        sha256 = hashlib.sha256(content).digest()
        name = sha256.hex()
        path = self.settings.store_dir / "blobs" / "sha256" / name[:2] / name[2:4] / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        with self.engine.begin() as connection:
            blob = connection.execute(select(Blob.id).where(Blob.sha256 == sha256)).scalar()
            if blob is None:
                blob = connection.execute(
                    insert(Blob)
                    .values(
                        sha256=sha256,
                        size_bytes=len(content),
                        mime="application/pdf",
                        kind="pdf",
                        state="ready",
                        page_count=pages,
                    )
                    .returning(Blob.id)
                ).scalar_one()
                for number in range(1, pages + 1):
                    connection.execute(
                        insert(Page).values(
                            blob_id=blob, page_no=number, width_pt=595.0, height_pt=842.0
                        )
                    )
            key, public_id = connection.execute(
                insert(Document)
                .values(
                    owner_id=owner,
                    source_id=1,
                    title=Path(filename).stem,
                    current_blob_id=blob,
                    visibility=visibility,
                )
                .returning(Document.id, Document.public_id)
            ).one()
            connection.execute(
                insert(DocumentVersion).values(
                    document_id=key,
                    blob_id=blob,
                    version_no=1,
                    filename=filename,
                    created_by=owner,
                )
            )
        self.recompute(key)
        return key, public_id

    def recompute(self, document_id: int) -> None:
        """The repository's own recompute."""
        with self.engine.begin() as connection:
            for statement in shares.reader_statements([document_id]):
                connection.execute(statement)

    def rows(self, sql: str, **parameters: Any) -> list[Any]:
        with self.engine.connect() as connection:
            return list(connection.execute(text(sql), parameters).all())


def started(harness: Harness) -> Iterator[TestClient]:
    with TestClient(harness.app) as client:
        yield client
