"""Share links: phase 1 only ends them, when a document's audience narrows."""

from __future__ import annotations

from sqlalchemy import Update, func, update
from sqlalchemy.ext.asyncio import AsyncSession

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
