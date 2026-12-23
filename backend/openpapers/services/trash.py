"""Deleting and restoring. What stays 30 days in the trash is removed by ``purge_trash``."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import forbidden, not_found
from ..repos import audit, documents, links
from ..schemas.documents import Document
from .documents import can_manage, readable, view
from .people import Actor


async def delete_document(db: AsyncSession, actor: Actor, public_id: UUID) -> None:
    """Move a document, with an e-mail its attachments, to the trash and end their links."""
    row = await readable(db, actor, public_id, lock=True)
    if not can_manage(row, actor):
        raise forbidden()
    await documents.trash(db, row.id)
    await links.revoke_all(db, row.id)
    await links.revoke_all(db, documents.attachments_below(row.id))
    await audit.record(db, "delete", actor_person_id=actor.id, document_id=row.id)
    await db.commit()


async def restore_document(db: AsyncSession, actor: Actor, public_id: UUID) -> Document:
    """Take a document back out of the trash. Its links stay ended."""
    row = await readable(db, actor, public_id, include_deleted=True, lock=True)
    if not can_manage(row, actor):
        # A deleted document is there only for who may restore it.
        raise not_found() if row.deleted_at is not None else forbidden()
    if row.deleted_at is not None:
        await documents.restore(db, row.id)
        await audit.record(db, "restore", actor_person_id=actor.id, document_id=row.id)
    answer = await view(db, actor, await readable(db, actor, public_id))
    await db.commit()
    return answer
