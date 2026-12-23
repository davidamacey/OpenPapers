"""Who else may read a document."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from ..schemas import shares as wire
from ..services import sharing
from .deps import REFUSALS, Db, Me

router = APIRouter(prefix="/v1", tags=["shares"], responses=REFUSALS)


@router.get("/documents/{document_id}/shares", operation_id="list_shares")
async def list_shares(document_id: UUID, actor: Me, db: Db) -> wire.ShareList:
    """Who the document is shared with."""
    return await sharing.list_shares(db, actor, document_id)


@router.post("/documents/{document_id}/shares", operation_id="add_share")
async def add_share(document_id: UUID, body: wire.ShareIn, actor: Me, db: Db) -> wire.ShareList:
    """Share with a person or a team."""
    return await sharing.add_share(db, actor, document_id, body)


@router.delete(
    "/documents/{document_id}/shares",
    operation_id="remove_share",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_share(
    document_id: UUID,
    actor: Me,
    db: Db,
    person_id: UUID | None = None,
    team: wire.TeamKey | None = None,
) -> None:
    """Take back the share of one person or team."""
    await sharing.remove_share(db, actor, document_id, person_id, team)
