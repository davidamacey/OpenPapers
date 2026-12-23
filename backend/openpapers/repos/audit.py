"""The audit log."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Executable, delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningDelete

from ..db.models import AuditEvent


async def record(
    session: AsyncSession,
    action: str,
    *,
    actor_person_id: int | None,
    document_id: int,
    detail: dict[str, str] | None = None,
) -> None:
    """One event. ``detail`` never holds text, a question or a file name."""
    await session.execute(event_statement(action, actor_person_id, document_id, detail))


def event_statement(
    action: str,
    actor_person_id: int | None,
    document_id: int,
    detail: dict[str, str] | None = None,
) -> Executable:
    """The row of one event; no actor for what the worker does by itself."""
    return insert(AuditEvent).values(
        action=action,
        actor_person_id=actor_person_id,
        document_id=document_id,
        detail=detail or {},
    )


def prune_statement(before: datetime, limit: int) -> ReturningDelete[tuple[int]]:
    """The oldest events from before a time: ``ix_audit_event_at``, then the primary key."""
    old = select(AuditEvent.id).where(AuditEvent.at < before).order_by(AuditEvent.at).limit(limit)
    return delete(AuditEvent).where(AuditEvent.id.in_(old)).returning(AuditEvent.id)


def prune(session: Session, before: datetime, limit: int) -> int:
    """Delete at most ``limit`` old events; how many. The worker's."""
    return len(session.execute(prune_statement(before, limit)).all())
