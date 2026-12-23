"""Pairs of alike documents."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from ..schemas import tags as wire
from ..schemas.documents import Document
from ..services import duplicates
from .deps import REFUSALS, Db, Me, Paged, Signed

router = APIRouter(prefix="/v1", tags=["duplicates"], responses=REFUSALS)


@router.get("/duplicates", operation_id="list_duplicates")
async def list_duplicates(signed: Signed, page: Paged) -> wire.DuplicateList:
    """Pairs of which the person reads both documents."""
    return await duplicates.list_duplicates(signed, page)


@router.post(
    "/duplicates/{pair_id}/dismiss",
    operation_id="dismiss_duplicate",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def dismiss_duplicate(pair_id: UUID, actor: Me, db: Db) -> None:
    """Keep both."""
    await duplicates.dismiss(db, actor, pair_id)


@router.post("/duplicates/{pair_id}/make-version", operation_id="make_version")
async def make_version(pair_id: UUID, actor: Me, db: Db) -> Document:
    """Make the newer document a version of the older one."""
    return await duplicates.make_version(db, actor, pair_id)
