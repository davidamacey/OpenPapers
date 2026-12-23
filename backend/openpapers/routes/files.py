"""A document's bytes and its e-mail body."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ..services import files
from ._stub import stub_router
from .deps import REFUSALS, Signed

router = APIRouter(prefix="/v1", tags=["files"], responses=REFUSALS)


@router.get(
    "/documents/{document_id}/file",
    operation_id="get_file",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def get_file(
    document_id: UUID, request: Request, signed: Signed, variant: files.Variant = "original"
) -> FileResponse:
    """The original or the view PDF, with Range."""
    from_start = request.headers.get("range", "bytes=0-").startswith("bytes=0-")
    found = await files.document_file(signed, document_id, variant, from_start=from_start)
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))


# Nothing stores an e-mail's headers and body yet.
email_router = stub_router("files", (("GET", "/documents/{document_id}/email", "get_email"),))
