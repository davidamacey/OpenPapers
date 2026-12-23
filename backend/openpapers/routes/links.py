"""Share links the person made."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from ..schemas import links as wire
from ..services import links
from .deps import REFUSALS, Db, Me, Paged, Signed

router = APIRouter(prefix="/v1", tags=["links"], responses=REFUSALS)


@router.post(
    "/documents/{document_id}/links",
    operation_id="create_link",
    status_code=status.HTTP_201_CREATED,
)
async def create_link(document_id: UUID, body: wire.LinkIn, signed: Signed) -> wire.LinkCreated:
    """A new share link; its token is shown once."""
    return await links.create_link(signed, document_id, body)


@router.get("/links", operation_id="list_links")
async def list_links(signed: Signed, page: Paged) -> wire.LinkList:
    """The links the person made, newest first."""
    return await links.list_links(signed, page)


@router.delete(
    "/links/{link_id}", operation_id="revoke_link", status_code=status.HTTP_204_NO_CONTENT
)
async def revoke_link(link_id: UUID, actor: Me, db: Db) -> None:
    """End a link."""
    await links.revoke_link(db, actor, link_id)
