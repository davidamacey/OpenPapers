"""The audit log."""

from __future__ import annotations

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import AuditEvent


async def record(
    session: AsyncSession,
    action: str,
    *,
    actor_person_id: int,
    document_id: int,
    detail: dict[str, str] | None = None,
) -> None:
    """One event. ``detail`` never holds text, a question or a file name."""
    await session.execute(
        insert(AuditEvent).values(
            action=action,
            actor_person_id=actor_person_id,
            document_id=document_id,
            detail=detail or {},
        )
    )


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
