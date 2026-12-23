"""Uploading files."""

from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Request, status

from ..schemas import documents as wire
from ..services import uploads
from .deps import REFUSALS, Signed

router = APIRouter(prefix="/v1", tags=["uploads"], responses=REFUSALS)

# The body is read as a stream, so FastAPI does not know it: the contract says it here.
MULTIPART_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file"],
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


def upload_of(request: Request) -> uploads.Upload:
    """The request's body, unread."""
    length = request.headers.get("content-length", "")
    return uploads.Upload(
        content_type=request.headers.get("content-type", ""),
        content_length=int(length) if length.isdigit() else None,
        body=request.stream(),
    )


@router.post(
    "/uploads",
    operation_id="upload",
    status_code=status.HTTP_202_ACCEPTED,
    responses={409: {"model": wire.DuplicateBody}},
    openapi_extra=MULTIPART_BODY,
)
async def upload(
    request: Request,
    signed: Signed,
    visibility: wire.Visibility = "private",
    keep_both: bool = False,
    tag: Annotated[list[UUID] | None, Query(max_length=50)] = None,
) -> wire.UploadResult:
    """Add one file; ``keep_both`` adds bytes the person already holds, ``tag`` tags it."""
    return await uploads.upload_document(
        signed,
        upload_of(request),
        visibility=visibility,
        keep_both=keep_both,
        tag_ids=tag or [],
    )
