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
