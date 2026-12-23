"""The statements of the household feed.

A document is in the feed when it is the household's (``family`` or ``household``), a member of
the Family team reads it (``doc_reader``), it is not in the trash and it may leave the house.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, DateTime, Row, and_, exists, literal, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ..db.models import (
    AuditEvent,
    Blob,
    Chunk,
    DocReader,
    Document,
    Page,
    Team,
    TeamMember,
)
from . import Query
from .documents import may_leave

_SHARED = ("family", "household")


@dataclass(frozen=True)
class After:
    """The last row of the page before."""

    updated_at: datetime
    public_id: UUID


def _family_reads() -> ColumnElement[bool]:
    return exists(
        select(DocReader.person_id)
        .join(TeamMember, TeamMember.person_id == DocReader.person_id)
        .join(Team, and_(Team.id == TeamMember.team_id, Team.key == "family"))
        .where(DocReader.document_id == Document.id)
        .correlate(Document)
    )


def _in_feed() -> list[ColumnElement[bool]]:
    return [
        Document.deleted_at.is_(None),
        Document.visibility.in_(_SHARED),
        _family_reads(),
        *may_leave(None),
    ]


def _page(
    statement: Query,
    since: datetime | None,
    after: After | None,
    limit: int,
    document: Any = Document,
) -> Query:
    """Keyset on (``updated_at``, ``id``): ``ix_document_updated_at_id``."""
    if since is not None:
        statement = statement.where(document.updated_at >= since)
    if after is not None:
        last = select(Document.id).where(Document.public_id == after.public_id).scalar_subquery()
        value = literal(after.updated_at, DateTime(timezone=True))
        statement = statement.where(tuple_(document.updated_at, document.id) > tuple_(value, last))
    return statement.order_by(document.updated_at, document.id).limit(limit)


def changes_statement(since: datetime | None, after: After | None, limit: int) -> Query:
    """Q-feed: the household's documents, oldest change first."""
    statement = select(Document.public_id, Document.revision, Document.updated_at)
    return _page(statement.where(*_in_feed()), since, after, limit)


def removed_statement(since: datetime | None, after: After | None, limit: int) -> Query:
    """Q-feed-deleted: documents that are not in the feed and may once have been.

    One was the household's when it still says so, or when the audit log holds the change that
    narrowed it, or the e-mail it is attached to, to ``private``
    (``ix_audit_event_document_id_at``). A document that was never shared is not named.

    "Not in the feed" is a look at the same row (``pk_document``) rather than the feed's tests
    negated in place: negated, their looks sit under an OR, where the planner reads them whole
    (every row the family reads) to hash them.
    """
    gone = aliased(Document, name="gone")
    narrowed = exists(
        select(AuditEvent.id)
        .where(
            or_(
                AuditEvent.document_id == gone.id,
                AuditEvent.document_id == gone.parent_id,
            ),
            AuditEvent.action == "unshare",
            AuditEvent.detail["visibility"].as_string() == "private",
        )
        .correlate(gone)
    )
    in_feed = select(Document.id).where(Document.id == gone.id, *_in_feed()).correlate(gone)
    statement = select(gone.public_id, gone.updated_at).where(
        or_(gone.visibility.in_(_SHARED), narrowed), ~exists(in_feed)
    )
    return _page(statement, since, after, limit, gone)


def asset_statement(public_id: UUID) -> Query:
    """One document of the feed (``uq_document_public_id``)."""
    return (
        select(
            Document.public_id,
            Document.title,
            Document.doc_date,
            Document.current_blob_id,
            Blob.sha256,
            Blob.recipe,
        )
        .join(Blob, Blob.id == Document.current_blob_id)
        .where(Document.public_id == public_id, *_in_feed())
    )


def passages_statement(blob_id: int, recipe: int, limit: int) -> Query:
    """The content's passages in reading order, with how their first page was read
    (``uq_chunk_blob_id_recipe_ordinal``, ``uq_page_blob_id_page_no``). The title chunk repeats
    the headings."""
    return (
        select(Chunk.kind, Chunk.heading, Chunk.elements, Chunk.text, Page.text_source)
        .outerjoin(Page, and_(Page.blob_id == Chunk.blob_id, Page.page_no == Chunk.page_from))
        .where(Chunk.blob_id == blob_id, Chunk.recipe == recipe, Chunk.kind != "title")
        .order_by(Chunk.ordinal)
        .limit(limit)
    )


async def changes(
    session: AsyncSession, since: datetime | None, after: After | None, limit: int
) -> list[Row[Any]]:
    """A page of the feed."""
    return list((await session.execute(changes_statement(since, after, limit))).all())


async def removed(
    session: AsyncSession, since: datetime | None, after: After | None, limit: int
) -> list[Row[Any]]:
    """A page of what to forget."""
    return list((await session.execute(removed_statement(since, after, limit))).all())


async def asset(session: AsyncSession, public_id: UUID) -> Row[Any] | None:
    """The document, or nothing when it is not in the feed."""
    return (await session.execute(asset_statement(public_id))).first()


async def passages(session: AsyncSession, blob_id: int, recipe: int, limit: int) -> list[Row[Any]]:
    """At most ``limit`` passages."""
    return list((await session.execute(passages_statement(blob_id, recipe, limit))).all())
