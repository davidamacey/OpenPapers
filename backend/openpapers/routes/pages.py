"""Page sizes and page images."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Header, Response
from fastapi import Path as PathParam
from fastapi.responses import FileResponse

from ..schemas import documents as wire
from ..services import files, pages
from .deps import REFUSALS, Paged, ReaderContext

router = APIRouter(prefix="/v1", tags=["pages"], responses=REFUSALS)


@router.get("/documents/{document_id}/pages", operation_id="list_pages")
async def list_pages(document_id: UUID, signed: ReaderContext, page: Paged) -> wire.PageList:
    """Page sizes, text source and OCR state."""
    return await pages.list_pages(signed, document_id, page)


@router.get(
    "/documents/{document_id}/pages/{page_no}/image",
    operation_id="get_page_image",
    response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def get_page_image(
    document_id: UUID,
    page_no: Annotated[int, PathParam(ge=1, le=1_000_000)],
    signed: ReaderContext,
    size: files.ImageSize = "page",
    if_none_match: Annotated[str, Header()] = "",
) -> Response:
    """One page as a JPEG."""
    found = await files.page_image(signed, document_id, page_no, size)
    etag = found.headers["ETag"]
    if etag in (tag.strip() for tag in if_none_match.split(",")):
        return Response(status_code=304, headers=dict(found.headers))
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))
