"""Shares, and ``doc_reader``: the one table that says who may read what."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from sqlalchemy import (
    CompoundSelect,
    Delete,
    Insert,
    Row,
    and_,
    delete,
    exists,
    func,
    insert,
    or_,
    select,
    union,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ..db.models import DocReader, Document, Person, Share, Team, TeamMember
from . import Query
from .documents import lineage, subtree_statement

# Which teams a visibility opens a document to.
_FAMILY = and_(Document.visibility == "family", Team.key == "family")
_HOUSEHOLD = and_(Document.visibility == "household", Team.key.in_(("family", "kids")))


@dataclass(frozen=True)
class Grant:
    """One share: exactly one of ``person_id`` and ``team_id``."""

    person_id: int | None
    team_id: int | None
    permission: str
    created_by: int


def lock_statement(document_ids: Sequence[int] | Query) -> Query:
    """Two recomputes of one document wait for each other (``pk_document``)."""
    return (
        select(Document.id)
        .where(Document.id.in_(document_ids))
        .order_by(Document.id)
        .with_for_update()
    )


def reader_statements(document_ids: Sequence[int] | Query) -> tuple[Delete, Insert]:
    """Replace the readers of these documents: two set statements in one transaction.

    Readers are the owner, the teams the visibility opens to, and the people and teams of the
    shares, a share of an e-mail reaching its attachments. ``private`` opens to no team. Uses
    ``ix_doc_reader_document_id``.
    """
    owners = select(Document.id, Document.owner_id).where(Document.id.in_(document_ids))
    by_visibility = (
        select(Document.id, TeamMember.person_id)
        .join(Team, or_(_FAMILY, _HOUSEHOLD))
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(Document.id.in_(document_ids))
    )
    chain = lineage(Document.id.in_(document_ids))
    shared_people = (
        select(chain.c.document_id, Share.person_id)
        .join(Share, Share.document_id == chain.c.holder_id)
        .where(Share.person_id.is_not(None))
    )
    shared_teams = (
        select(chain.c.document_id, TeamMember.person_id)
        .join(Share, Share.document_id == chain.c.holder_id)
        .join(TeamMember, TeamMember.team_id == Share.team_id)
    )
    wanted: CompoundSelect[*tuple[Any, ...]] = union(
        owners, by_visibility, shared_people, shared_teams
    )
    return (
        delete(DocReader).where(DocReader.document_id.in_(document_ids)),
        insert(DocReader).from_select(["document_id", "person_id"], wanted),
    )


async def recompute_readers(session: AsyncSession, document_ids: Sequence[int] | Query) -> None:
    """Make ``doc_reader`` match owner, visibility, shares and teams, for these documents and
    their attachments."""
    ids = subtree_statement(document_ids)
    await session.execute(lock_statement(ids))
    removed, added = reader_statements(ids)
    await session.execute(removed)
    await session.execute(added)


def recompute_left_behind(session: Session, document_ids: Sequence[int]) -> None:
    """:func:`recompute_readers` on the worker's session."""
    ids = subtree_statement(document_ids)
    session.execute(lock_statement(ids))
    removed, added = reader_statements(ids)
    session.execute(removed)
    session.execute(added)


def opened_by_teams() -> Query:
    """The documents a team opens, by visibility or by a share (``ix_share_team_id``): whose
    readers change when somebody joins or leaves a team. Their attachments come with the
    recompute."""
    team_share = exists(
        select(Share.document_id).where(
            Share.document_id == Document.id, Share.team_id.is_not(None)
        )
    )
    return select(Document.id).where(
        or_(Document.visibility.in_(("family", "household")), team_share)
    )


async def allow_long(session: AsyncSession, timeout_ms: int) -> None:
    """Raise the statement limit until this transaction ends (PostgreSQL ``set_config``)."""
    await session.execute(select(func.set_config("statement_timeout", str(timeout_ms), True)))


def list_statement(document_id: int) -> Query:
    """A document's shares with their grantee (``uq_share_document_id_person_id_team_id``)."""
    return (
        select(
            Person.public_id.label("person_public_id"),
            Person.display_name,
            Team.key.label("team"),
            Share.permission,
            Share.created_at,
        )
        .outerjoin(Person, Person.id == Share.person_id)
        .outerjoin(Team, Team.id == Share.team_id)
        .where(Share.document_id == document_id)
        .order_by(Share.id)
    )


async def list_for(session: AsyncSession, document_id: int) -> list[Row[Any]]:
    """Everybody the document is shared with."""
    return list((await session.execute(list_statement(document_id))).all())


async def remove(
    session: AsyncSession, document_id: int, *, person_id: int | None, team_id: int | None
) -> bool:
    """Take one grantee's share away; whether there was one."""
    grantee = Share.person_id == person_id if person_id is not None else Share.team_id == team_id
    result = await session.execute(
        delete(Share).where(Share.document_id == document_id, grantee).returning(Share.id)
    )
    return result.first() is not None


async def put(session: AsyncSession, document_id: int, grant: Grant) -> None:
    """Share with one grantee, replacing an earlier share with the same one."""
    await remove(session, document_id, person_id=grant.person_id, team_id=grant.team_id)
    await session.execute(insert(Share).values(document_id=document_id, **asdict(grant)))
