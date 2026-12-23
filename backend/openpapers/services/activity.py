"""A document's activity, for who manages it: the audit log, without ids of links or tokens."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row

from .. import cursors
from ..errors import bad_request, forbidden
from ..repos import audit
from ..schemas.common import PersonRef
from ..schemas.documents import Activity, ActivityList
from .context import Context, Paging
from .documents import can_manage, readable


def _entry(row: Row[Any]) -> Activity:
    detail = row.detail
    return Activity(
        at=row.at,
        action=row.action,
        actor=None
        if row.actor_public_id is None
        else PersonRef(id=row.actor_public_id, name=row.actor_name),
        via_link=row.actor_public_id is None and "link" in detail,
        refused=detail.get("outcome") == "refused",
        visibility=detail.get("visibility"),
    )


def _page(found: list[Row[Any]], size: int) -> list[Row[Any]]:
    """At most ``size`` rows that do not end inside a group of one moment: the cursor is a time,
    so the next page must be able to begin after it."""
    page = found[:size]
    if len(found) > size:
        while len(page) > 1 and page[-1].at == found[size].at:
            page.pop()
    return page


async def list_activity(ctx: Context, public_id: UUID, paging: Paging) -> ActivityList:
    """What was done to the document, newest first."""
    row = await readable(ctx.db, ctx.actor, public_id)
    if not can_manage(row, ctx.actor):
        raise forbidden()
    size = paging.limit or ctx.resources.settings.page_size
    secret = ctx.resources.settings.cursor_secret
    before = None
    if paging.cursor is not None:
        payload = cursors.decode(secret, paging.cursor)
        if "a" not in payload:
            raise bad_request("That page cursor is not valid.")
        before = datetime.fromisoformat(payload["a"])
    found = await audit.history(ctx.db, row.id, before, size + 1)
    page = _page(found, size)
    more = len(found) > len(page)
    return ActivityList(
        items=[_entry(event) for event in page],
        next_cursor=cursors.encode(secret, {"a": page[-1].at.isoformat()}) if more else None,
    )
