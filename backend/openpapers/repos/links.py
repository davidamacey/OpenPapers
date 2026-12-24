"""Share links. A guest reads a document as the link's maker reads it: every read here joins
``doc_reader`` on ``created_by`` (guests) or on the person who asks."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    DateTime,
    Row,
    Update,
    func,
    insert,
    literal,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningUpdate

from ..db.models import Blob, DocReader, Document, Person, ShareLink
from . import Query


@dataclass(frozen=True)
class NewLink:
    """The columns of a new link; the token's hash, never the token."""

    document_id: int
    token_sha256: bytes
    created_at: datetime
    expires_at: datetime
    passphrase_argon2: str | None
    allow_download: bool
    max_uses: int | None
    created_by: int


@dataclass(frozen=True)
class After:
    """The last link of the page before."""

    created_at: datetime
    public_id: UUID


async def add(session: AsyncSession, new: NewLink) -> UUID:
    """A new link; the id the wire knows."""
    statement = insert(ShareLink).values(**asdict(new)).returning(ShareLink.public_id)
    public_id: UUID = (await session.execute(statement)).scalar_one()
    return public_id


def live_statement(token_sha256: bytes, now: datetime) -> Query:
    """A link that is neither ended nor expired, with its document as its maker reads it: the
    maker is still enabled and a reader (``uq_share_link_token_sha256``, ``pk_doc_reader``)."""
    return (
        select(
            ShareLink.id.label("link_id"),
            ShareLink.public_id.label("link_public_id"),
            ShareLink.passphrase_argon2,
            ShareLink.allow_download,
            Document.id,
            Document.title,
            Document.current_blob_id,
            Blob.sha256,
            Blob.mime,
            Blob.recipe,
        )
        .select_from(ShareLink)
        .join(Document, Document.id == ShareLink.document_id)
        .join(
            DocReader,
            (DocReader.document_id == Document.id) & (DocReader.person_id == ShareLink.created_by),
        )
        .join(Person, Person.id == ShareLink.created_by)
        .join(Blob, Blob.id == Document.current_blob_id)
        .where(
            ShareLink.token_sha256 == token_sha256,
            ShareLink.revoked_at.is_(None),
            ShareLink.expires_at > now,
            Document.deleted_at.is_(None),
            Person.disabled_at.is_(None),
        )
    )


async def live(session: AsyncSession, token_sha256: bytes, now: datetime) -> Row[Any] | None:
    """The link a guest holds, if it still works."""
    return (await session.execute(live_statement(token_sha256, now))).first()


def use_statement(link_id: int, now: datetime) -> ReturningUpdate[tuple[int]]:
    """Count one opening, unless the link is spent; primary key. One statement, so that two
    openings cannot both take the last use."""
    return (
        update(ShareLink)
        .where(
            ShareLink.id == link_id,
            ShareLink.revoked_at.is_(None),
            ShareLink.expires_at > now,
            or_(ShareLink.max_uses.is_(None), ShareLink.uses < ShareLink.max_uses),
        )
        .values(uses=ShareLink.uses + 1)
        .returning(ShareLink.id)
    )


async def use(session: AsyncSession, link_id: int, now: datetime) -> bool:
    """Take one use; whether there was one left."""
    return (await session.execute(use_statement(link_id, now))).first() is not None


def mine_statement(person_id: int, now: datetime, after: After | None, limit: int) -> Query:
    """The links a person made, newest first
    (``ix_share_link_created_by_created_at``, ``pk_doc_reader``)."""
    ended = or_(
        ShareLink.revoked_at.is_not(None),
        ShareLink.expires_at <= now,
        func.coalesce(ShareLink.uses >= ShareLink.max_uses, False),
    )
    statement = (
        select(
            ShareLink.public_id,
            ShareLink.created_at,
            ShareLink.expires_at,
            ShareLink.uses,
            ShareLink.max_uses,
            ShareLink.allow_download,
            ShareLink.passphrase_argon2.is_not(None).label("passphrase"),
            ended.label("ended"),
            Document.public_id.label("document_public_id"),
            Document.title,
        )
        .select_from(ShareLink)
        .join(Document, Document.id == ShareLink.document_id)
        .join(
            DocReader,
            (DocReader.document_id == Document.id) & (DocReader.person_id == person_id),
        )
        .where(ShareLink.created_by == person_id)
    )
    if after is not None:
        last = select(ShareLink.id).where(ShareLink.public_id == after.public_id).scalar_subquery()
        value = literal(after.created_at, DateTime(timezone=True))
        statement = statement.where(
            tuple_(ShareLink.created_at, ShareLink.id) < tuple_(value, last)
        )
    return statement.order_by(ShareLink.created_at.desc(), ShareLink.id.desc()).limit(limit)


async def mine(
    session: AsyncSession, person_id: int, now: datetime, after: After | None, limit: int
) -> list[Row[Any]]:
    """One page of the person's links."""
    statement = mine_statement(person_id, now, after, limit)
    return list((await session.execute(statement)).all())


def one_statement(person_id: int, public_id: UUID) -> Query:
    """A link whose document the person may read (``uq_share_link_public_id``,
    ``pk_doc_reader``)."""
    return (
        select(
            ShareLink.id,
            ShareLink.created_by,
            ShareLink.revoked_at,
            Document.id.label("document_id"),
            Document.owner_id,
        )
        .select_from(ShareLink)
        .join(Document, Document.id == ShareLink.document_id)
        .join(
            DocReader,
            (DocReader.document_id == Document.id) & (DocReader.person_id == person_id),
        )
        .where(ShareLink.public_id == public_id)
    )


async def one(session: AsyncSession, person_id: int, public_id: UUID) -> Row[Any] | None:
    """The link, or nothing when this person cannot read its document."""
    return (await session.execute(one_statement(person_id, public_id))).first()


async def revoke(session: AsyncSession, link_id: int) -> None:
    """End one link; primary key."""
    await session.execute(
        update(ShareLink)
        .where(ShareLink.id == link_id, ShareLink.revoked_at.is_(None))
        .values(revoked_at=func.current_timestamp())
    )


def revoke_statement(document_ids: int | Query) -> Update:
    """``ix_share_link_document_id``."""
    of_these = (
        ShareLink.document_id == document_ids
        if isinstance(document_ids, int)
        else ShareLink.document_id.in_(document_ids)
    )
    return (
        update(ShareLink)
        .where(of_these, ShareLink.revoked_at.is_(None))
        .values(revoked_at=func.current_timestamp())
    )


async def revoke_all(session: AsyncSession, document_ids: int | Query) -> None:
    """End every open link of the document, or of every document a query names."""
    await session.execute(revoke_statement(document_ids))


def expire_statement(now: datetime) -> ReturningUpdate[tuple[int]]:
    """Partial ``ix_share_link_expires_at``: open links only."""
    return (
        update(ShareLink)
        .where(ShareLink.revoked_at.is_(None), ShareLink.expires_at <= now)
        .values(revoked_at=now)
        .returning(ShareLink.id)
    )


def expire(session: Session) -> int:
    """End the links whose time is up; how many. The worker's."""
    return len(session.execute(expire_statement(datetime.now(UTC))).all())
