"""The audit log."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Executable, Row, delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningDelete

from ..db.models import AuditEvent, Person
from . import Query


async def record(
    session: AsyncSession,
    action: str,
    *,
    actor_person_id: int | None,
    document_id: int,
    detail: dict[str, str] | None = None,
) -> None:
    """One event; no actor is a guest or the worker. ``detail`` never holds text, a question, a
    file name or a link's token."""
    await session.execute(event_statement(action, actor_person_id, document_id, detail))


def event_statement(
    action: str,
    actor_person_id: int | None,
    document_id: int,
    detail: dict[str, str] | None = None,
) -> Executable:
    """The row of one event; no actor for a guest or for what the worker does by itself."""
    return insert(AuditEvent).values(
        action=action,
        actor_person_id=actor_person_id,
        document_id=document_id,
        detail=detail or {},
    )


def history_statement(document_id: int, before: datetime | None, limit: int) -> Query:
    """A document's events, newest first (``ix_audit_event_document_id_at``). The caller has
    checked that the person may see them."""
    statement = (
        select(
            AuditEvent.at,
            AuditEvent.action,
            AuditEvent.detail,
            Person.public_id.label("actor_public_id"),
            Person.display_name.label("actor_name"),
        )
        .outerjoin(Person, Person.id == AuditEvent.actor_person_id)
        .where(AuditEvent.document_id == document_id)
    )
    if before is not None:
        statement = statement.where(AuditEvent.at < before)
    return statement.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(limit)


async def history(
    session: AsyncSession, document_id: int, before: datetime | None, limit: int
) -> list[Row[Any]]:
    """One page of a document's events."""
    return list((await session.execute(history_statement(document_id, before, limit))).all())


def prune_statement(before: datetime, limit: int) -> ReturningDelete[tuple[int]]:
    """The oldest events from before a time: ``ix_audit_event_at``, then the primary key."""
    old = select(AuditEvent.id).where(AuditEvent.at < before).order_by(AuditEvent.at).limit(limit)
    return delete(AuditEvent).where(AuditEvent.id.in_(old)).returning(AuditEvent.id)


def prune(session: Session, before: datetime, limit: int) -> int:
    """Delete at most ``limit`` old events; how many. The worker's."""
    return len(session.execute(prune_statement(before, limit)).all())


async def record_program(
    session: AsyncSession, action: str, principal_id: int, detail: dict[str, str] | None = None
) -> None:
    """One event of a program itself: its tokens, grants and refusals. ``detail`` never holds a
    token."""
    await session.execute(
        insert(AuditEvent).values(
            action=action, actor_principal_id=principal_id, detail=detail or {}
        )
    )


async def record_cited(
    session: AsyncSession, person_id: int, document_id: int, principal_id: int | None
) -> None:
    """``ask_cited``, naming the person and, when a program asked for them, the program."""
    await session.execute(
        insert(AuditEvent).values(
            action="ask_cited",
            actor_person_id=person_id,
            actor_principal_id=principal_id,
            document_id=document_id,
        )
    )
