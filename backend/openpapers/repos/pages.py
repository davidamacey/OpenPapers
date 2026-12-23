"""Pages of a blob. The blob id comes from a document the person was checked against."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Page
from . import Query


def list_statement(blob_id: int, after: int, limit: int) -> Query:
    """Q-pages: keyset on ``page_no`` (``uq_page_blob_id_page_no``)."""
    return (
        select(
            Page.page_no,
            Page.width_pt,
            Page.height_pt,
            Page.rotation,
            Page.text_source,
            Page.ocr_state,
        )
        .where(Page.blob_id == blob_id, Page.page_no > after)
        .order_by(Page.page_no)
        .limit(limit)
    )


def one_statement(blob_id: int, page_no: int) -> Query:
    """Whether a page exists (``uq_page_blob_id_page_no``)."""
    return select(Page.page_no).where(Page.blob_id == blob_id, Page.page_no == page_no)


async def list_after(session: AsyncSession, blob_id: int, after: int, limit: int) -> list[Row[Any]]:
    """The pages after ``after``."""
    return list((await session.execute(list_statement(blob_id, after, limit))).all())


async def exists(session: AsyncSession, blob_id: int, page_no: int) -> bool:
    """Whether the blob has this page."""
    return (await session.execute(one_statement(blob_id, page_no))).first() is not None
