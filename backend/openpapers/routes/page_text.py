"""The words of a document's pages."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query

from ..schemas import documents as wire
from ..services import page_text
from .deps import REFUSALS, ReaderContext

router = APIRouter(prefix="/v1", tags=["pages"], responses=REFUSALS)


@router.get("/documents/{document_id}/text", operation_id="get_page_text")
async def get_page_text(
    document_id: UUID, signed: ReaderContext, query: Annotated[wire.PageTextQuery, Query()]
) -> wire.PageText:
    """The words of at most 3 pages, at most 12,000 characters."""
    return await page_text.page_text(signed, document_id, query)
