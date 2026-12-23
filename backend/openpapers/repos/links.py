"""Share links: phase 1 only ends them, when a document's audience narrows or their time is up."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Update, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningUpdate

from ..db.models import ShareLink
from . import Query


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
