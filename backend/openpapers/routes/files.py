"""A document's bytes, its e-mail body and its spreadsheet grid."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ..clients.engine_models import SheetGrid
from ..schemas.email import Email
from ..services import files, messages
from .deps import REFUSALS, ReaderContext, Signed

router = APIRouter(prefix="/v1", tags=["files"], responses=REFUSALS)


@router.get(
    "/documents/{document_id}/file",
    operation_id="get_file",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def get_file(
    document_id: UUID, request: Request, signed: ReaderContext, variant: files.Variant = "original"
) -> FileResponse:
    """The original or the view PDF, with Range."""
    from_start = request.headers.get("range", "bytes=0-").startswith("bytes=0-")
    found = await files.document_file(signed, document_id, variant, from_start=from_start)
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))


@router.get(
    "/documents/{document_id}/sheet",
    operation_id="get_sheet",
    response_class=FileResponse,
    responses={200: {"model": SheetGrid}},
)
async def get_sheet(document_id: UUID, signed: Signed) -> FileResponse:
    """A spreadsheet's cells, sheet by sheet, within the viewer's bounds."""
    found = await files.sheet_grid(signed, document_id)
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))


@router.get("/documents/{document_id}/email", operation_id="get_email")
async def get_email(document_id: UUID, signed: Signed) -> Email:
    """An e-mail's headers, sanitised body and attachments."""
    return await messages.email_of(signed, document_id)
