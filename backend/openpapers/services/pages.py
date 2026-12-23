"""Page sizes of a document."""

from __future__ import annotations

from uuid import UUID

from .. import cursors
from ..repos import pages
from ..schemas.documents import PageInfo, PageList
from .context import Context, Paging
from .documents import readable_content

# A viewer lays out every page at once; this many per request.
DEFAULT_LIMIT = 100


async def list_pages(ctx: Context, public_id: UUID, paging: Paging) -> PageList:
    """Pages in order, after the cursor."""
    row = await readable_content(ctx.db, ctx.actor, public_id)
    size = paging.limit or DEFAULT_LIMIT
    secret = ctx.resources.settings.cursor_secret
    after = 0 if paging.cursor is None else int(cursors.decode(secret, paging.cursor).get("n", 0))
    found = await pages.list_after(ctx.db, row.current_blob_id, after, size + 1)
    more = len(found) > size
    found = found[:size]
    return PageList(
        items=[PageInfo.model_validate(page, from_attributes=True) for page in found],
        next_cursor=cursors.encode(secret, {"n": found[-1].page_no}) if more else None,
    )
