"""The repositories on PostgreSQL: what SQLite cannot show (the db tier)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from datetime import date

import pytest
from pg_database import migrated_database
from sqlalchemy import create_engine, delete, func, insert, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from openpapers.db.models import Blob, Document
from openpapers.repos import documents, people, shares, trash
from openpapers.repos.documents import ListFilter

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    with migrated_database() as made:
        yield made


@pytest.fixture
async def db(url: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(url, poolclass=NullPool)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        yield session
        await session.rollback()
    await engine.dispose()


async def person(db: AsyncSession, login: str) -> int:
    new = people.NewPerson(f"local:{login}", login, None, "member", "x")
    return await people.add(db, new)


async def document(db: AsyncSession, owner: int, sha256: bytes) -> int:
    blob = await documents.ensure_blob(db, sha256, 4)
    source = await documents.upload_source_id(db)
    new = documents.NewDocument(owner, source, "t", blob.id, "private", "t.pdf")
    key, _ = await documents.create(db, new)
    await shares.recompute_readers(db, [key])
    return key


async def test_one_content_is_one_blob(db: AsyncSession) -> None:
    first = await documents.ensure_blob(db, b"a" * 32, 1)
    again = await documents.ensure_blob(db, b"a" * 32, 1)

    assert first.id == again.id
    assert (await db.execute(select(func.count()).select_from(Blob))).scalar_one() == 1


async def test_a_grantee_is_shared_with_once(db: AsyncSession) -> None:
    ann, bob = await person(db, "ann"), await person(db, "bob")
    key = await document(db, ann, b"b" * 32)
    for permission in ("view", "edit"):
        await shares.put(db, key, shares.Grant(bob, None, permission, ann))

    assert [row.permission for row in await shares.list_for(db, key)] == ["edit"]
    with pytest.raises(IntegrityError):
        await db.execute(
            text("INSERT INTO share (document_id, person_id, permission) VALUES (:d, :p, 'view')"),
            {"d": key, "p": bob},
        )


async def test_the_date_order_pages_past_the_undated(db: AsyncSession) -> None:
    ann = await person(db, "dora")
    keys = [await document(db, ann, bytes([n]) * 32) for n in range(3)]
    await db.execute(
        text("UPDATE document SET doc_date = DATE '2025-01-01' WHERE id = :i"), {"i": keys[0]}
    )
    wanted = ListFilter(sort="date")

    first = await documents.list_page(db, ann, wanted, None, 2)
    last = first[-1]
    after = documents.After(date.min, last.public_id)
    rest = await documents.list_page(db, ann, wanted, after, 2)

    assert [row.id for row in first + rest] == [keys[0], keys[2], keys[1]]


async def test_deleting_a_document_takes_its_readers(db: AsyncSession) -> None:
    ann = await person(db, "erin")
    key = await document(db, ann, b"e" * 32)

    await db.execute(delete(Document).where(Document.id == key))

    left = await db.execute(
        text("SELECT count(*) FROM doc_reader WHERE document_id = :d"), {"d": key}
    )
    assert left.scalar_one() == 0


def test_a_content_whose_original_is_being_deleted_is_recorded_only_afterwards(url: str) -> None:
    content = b"z" * 32
    engine = create_engine(url, poolclass=NullPool)
    removed: list[bytes] = []

    def record() -> None:
        with engine.begin() as other:
            other.execute(text("SET LOCAL lock_timeout = '500ms'"))
            other.execute(insert(Blob).values(sha256=content, size_bytes=1))

    def remove(wanted: bytes) -> None:
        with pytest.raises(OperationalError, match="lock timeout"):
            record()
        removed.append(wanted)

    with Session(engine) as session:
        trash.remove_originals(session, [content], remove)

    assert removed == [content]
    # The hold is gone and left no row, so the same content can be recorded now.
    record()
    with engine.begin() as connection:
        connection.execute(delete(Blob).where(Blob.sha256 == content))
    engine.dispose()
