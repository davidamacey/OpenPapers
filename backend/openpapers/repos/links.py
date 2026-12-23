"""Share links: phase 1 only ends them, when a document's audience narrows or their time is up."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Update, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningUpdate

from ..db.models import ShareLink


def revoke_statement(document_id: int) -> Update:
    """``ix_share_link_document_id``."""
    return (
        update(ShareLink)
        .where(ShareLink.document_id == document_id, ShareLink.revoked_at.is_(None))
        .values(revoked_at=func.current_timestamp())
    )


async def revoke_all(session: AsyncSession, document_id: int) -> None:
    """End every open link of the document."""
    await session.execute(revoke_statement(document_id))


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
