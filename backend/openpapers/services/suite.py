"""The household feed and who-am-I, for programs (plan section 16)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID

from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncSession

from .. import cursors
from ..auth.service_tokens import Caller, aware
from ..errors import bad_request, not_found
from ..repos import documents, people, service, suite
from ..resources import Resources
from ..schemas.suite import (
    DeletedPage,
    DeletedQuery,
    DeletedRef,
    FeedAsset,
    FeedItem,
    FeedLink,
    FeedPage,
    FeedQuery,
    FeedRef,
    FeedTrack,
    GrantedPerson,
    PrincipalRef,
    TrackKind,
    Whoami,
)
from .files import PROTECT, StoredFile, derived_dir

log = logging.getLogger(__name__)

# What one answer holds at most; OpenSuite reads at most 8 MiB.
MAX_PASSAGES = 3000
MAX_CHARS = 4_000_000


def _utc(moment: datetime) -> datetime:
    return aware(moment).astimezone(UTC)


async def _page(
    resources: Resources,
    feed: str,
    cursor: str | None,
    limit: int,
    read: Callable[[suite.After | None, int], Awaitable[list[Row[Any]]]],
) -> tuple[Sequence[Row[Any]], str | None]:
    """One page of a list and the cursor of the next; a cursor opens only its own list."""
    secret = resources.settings.cursor_secret
    after = None
    if cursor is not None:
        payload = cursors.decode(secret, cursor)
        if payload.get("f") != feed:
            raise bad_request("That page cursor is not valid.")
        after = suite.After(datetime.fromisoformat(payload["v"]), UUID(payload["id"]))
    rows = await read(after, limit + 1)
    if len(rows) <= limit:
        return rows, None
    last = rows[limit - 1]
    position = {"f": feed, "v": _utc(last.updated_at).isoformat(), "id": str(last.public_id)}
    return rows[:limit], cursors.encode(secret, position)


async def list_assets(db: AsyncSession, resources: Resources, query: FeedQuery) -> FeedPage:
    """The household's documents, oldest change first."""
    since = query.updated_since.astimezone(UTC) if query.updated_since else None

    async def read(after: suite.After | None, limit: int) -> list[Row[Any]]:
        return await suite.changes(db, since, after, limit)

    rows, next_cursor = await _page(resources, "assets", query.cursor, query.limit, read)
    return FeedPage(
        items=[
            FeedRef(
                external_id=row.public_id,
                kind="document",
                fingerprint=str(row.revision),
                updated_at=_utc(row.updated_at),
            )
            for row in rows
        ],
        next_cursor=next_cursor,
    )


async def list_deleted(db: AsyncSession, resources: Resources, query: DeletedQuery) -> DeletedPage:
    """What the portal should forget, oldest change first."""
    since = query.since.astimezone(UTC) if query.since else None

    async def read(after: suite.After | None, limit: int) -> list[Row[Any]]:
        return await suite.removed(db, since, after, limit)

    rows, next_cursor = await _page(resources, "deleted", query.cursor, query.limit, read)
    return DeletedPage(
        items=[
            DeletedRef(external_id=row.public_id, updated_at=_utc(row.updated_at)) for row in rows
        ],
        next_cursor=next_cursor,
    )


def _track_kind(row: Row[Any]) -> TrackKind:
    if row.kind == "table":
        return "table"
    if row.kind == "email_header":
        return "email"
    return "ocr" if row.text_source == "ocr" else "text"


def _tracks(rows: Sequence[Row[Any]], model: str) -> list[FeedTrack]:
    items: dict[TrackKind, list[FeedItem]] = {}
    size = 0
    for row in rows:
        if not row.elements:
            continue
        size += len(row.text)
        if size > MAX_CHARS:
            log.warning("feed: a document's passages were cut at %d characters", MAX_CHARS)
            break
        first = row.elements[0]
        items.setdefault(_track_kind(row), []).append(
            FeedItem(
                text=row.text,
                label=row.heading or None,
                page=first["page"],
                region=tuple(first["box"]),
                origin="model",
            )
        )
    return [FeedTrack(kind=kind, model=model, items=found) for kind, found in items.items()]


async def _asset_row(db: AsyncSession, public_id: UUID) -> Row[Any]:
    row = await suite.asset(db, public_id)
    if row is None:
        raise not_found()
    return row


async def get_asset(db: AsyncSession, public_id: UUID) -> FeedAsset:
    """One document with its passages."""
    row = await _asset_row(db, public_id)
    rows = await suite.passages(db, row.current_blob_id, row.recipe, MAX_PASSAGES)
    done = {s.stage for s in await documents.stages(db, row.current_blob_id) if s.state == "done"}
    await db.commit()
    maker = "docling" if "layout" in done else "engine"
    captured = datetime.combine(row.doc_date, time(12), UTC) if row.doc_date else None
    return FeedAsset(
        external_id=row.public_id,
        kind="document",
        title=row.title,
        captured_at=captured,
        link=FeedLink(page_path=f"/d/{row.public_id}"),
        content_sha256=row.sha256.hex(),
        tracks=_tracks(rows, f"{maker}-r{row.recipe}"),
    )


async def thumbnail(db: AsyncSession, resources: Resources, public_id: UUID) -> StoredFile:
    """The first page, small; 404 until there is one."""
    row = await _asset_row(db, public_id)
    await db.commit()
    base = derived_dir(resources.settings.store_dir, row.sha256, row.recipe)
    path = base / "thumbs" / "1.jpg"
    if not await asyncio.to_thread(path.is_file):
        raise not_found()
    headers = {
        **PROTECT,
        "Cache-Control": "private, max-age=86400",
        "ETag": f'"{row.sha256.hex()}-r{row.recipe}-thumb-1"',
    }
    return StoredFile(path, "image/jpeg", headers)


async def whoami(db: AsyncSession, caller: Caller) -> Whoami:
    """The program, its scopes and whom it may act for."""
    granted = await service.people(db, caller.principal_id, people.MAX_PEOPLE)
    await db.commit()
    return Whoami(
        principal=PrincipalRef(id=caller.principal_public_id, name=caller.name),
        scopes=list(caller.scopes),
        expires_at=_utc(caller.expires_at),
        people=[GrantedPerson(id=p.public_id, display_name=p.display_name) for p in granted],
    )
