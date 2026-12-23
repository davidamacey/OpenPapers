"""The library and one document: reading, changing, deleting and watching."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, func
from sqlalchemy.ext.asyncio import AsyncSession

from .. import cursors
from ..errors import bad_request, forbidden, not_found, not_ready
from ..queue import INGEST_QUEUE, STORE_TASK, QueueUnavailable
from ..repos import audit, documents, links, shares
from ..resources import Resources
from ..schemas.common import PersonRef
from ..schemas.documents import (
    Document,
    DocumentCard,
    DocumentChange,
    DocumentEvent,
    DocumentList,
    StageInfo,
    Version,
    VersionList,
)
from .context import Context, Paging
from .people import Actor

log = logging.getLogger(__name__)

# How open each visibility is; a smaller number after a change narrows the audience.
_REACH = {"private": 0, "family": 1, "household": 2}
EVENT_INTERVAL_S = 1.0
# A stream ends by itself; the page asks again.
MAX_EVENTS = 600


def _card_fields(row: Row[Any], actor: Actor) -> dict[str, Any]:
    return {
        "id": row.public_id,
        "title": row.title,
        "kind": row.kind,
        "state": row.state,
        "page_count": row.page_count,
        "visibility": row.visibility,
        "doc_date": row.doc_date,
        "added_at": row.added_at,
        "owner": PersonRef(id=row.owner_public_id, name=row.owner_name),
        "mine": row.owner_id == actor.id,
    }


def can_manage(row: Row[Any], actor: Actor) -> bool:
    """Delete and share: the owner, and admins who can read it."""
    return bool(row.owner_id == actor.id or actor.is_admin)


def can_edit(row: Row[Any], actor: Actor) -> bool:
    """Title, date and new versions: who manages it, or holds an ``edit`` share."""
    return can_manage(row, actor) or bool(row.shared_edit)


async def readable(
    db: AsyncSession,
    actor: Actor,
    public_id: UUID,
    *,
    include_deleted: bool = False,
    lock: bool = False,
) -> Row[Any]:
    """The document row, or 404: not there and not readable look the same."""
    row = await documents.get(db, actor.id, public_id, include_deleted=include_deleted, lock=lock)
    if row is None:
        raise not_found()
    return row


async def readable_content(db: AsyncSession, actor: Actor, public_id: UUID) -> Row[Any]:
    """:func:`readable` for who sends pages or bytes: a program gets them only of documents that
    may leave the house."""
    row = await documents.content(db, actor.id, public_id, outward=actor.delegated)
    if row is None:
        raise not_found()
    return row


async def view(db: AsyncSession, actor: Actor, row: Row[Any]) -> Document:
    """The wire form of one document."""
    name = await documents.filename(db, row.id, row.current_blob_id)
    return Document(
        **_card_fields(row, actor),
        mime=row.mime,
        size_bytes=row.size_bytes,
        filename=name or row.title,
        updated_at=row.updated_at,
        revision=row.revision,
        sensitive=row.sensitive,
        can_edit=can_edit(row, actor),
        can_manage=can_manage(row, actor),
    )


def _decode_after(resources: Resources, cursor: str | None, sort: str) -> documents.After | None:
    if cursor is None:
        return None
    payload = cursors.decode(resources.settings.cursor_secret, cursor)
    if payload.get("s") != sort:
        raise bad_request("That page cursor is not valid.")
    value: str = payload["v"]
    parse = datetime.fromisoformat if sort == "added" else date.fromisoformat
    return documents.After(parse(value), UUID(payload["id"]))


def _encode_after(resources: Resources, row: Row[Any], sort: str) -> str:
    value = row.added_at.isoformat() if sort == "added" else (row.doc_date or date.min).isoformat()
    payload = {"s": sort, "v": value, "id": str(row.public_id)}
    return cursors.encode(resources.settings.cursor_secret, payload)


async def list_documents(
    ctx: Context, wanted: documents.ListFilter, paging: Paging
) -> DocumentList:
    """A page of what the person may read."""
    wanted = replace(wanted, outward=ctx.actor.delegated)
    size = paging.limit or ctx.resources.settings.page_size
    after = _decode_after(ctx.resources, paging.cursor, wanted.sort)
    rows = await documents.list_page(ctx.db, ctx.actor.id, wanted, after, size + 1)
    more = len(rows) > size
    rows = rows[:size]
    return DocumentList(
        items=[DocumentCard(**_card_fields(row, ctx.actor)) for row in rows],
        next_cursor=_encode_after(ctx.resources, rows[-1], wanted.sort) if more else None,
    )


async def get_document(db: AsyncSession, actor: Actor, public_id: UUID) -> Document:
    """One document."""
    return await view(db, actor, await readable(db, actor, public_id))


async def change_document(
    db: AsyncSession, actor: Actor, public_id: UUID, body: DocumentChange
) -> Document:
    """Title and date need edit rights; visibility and the sensitive mark need manage rights."""
    row = await readable(db, actor, public_id, lock=True)
    given = body.model_dump(exclude_unset=True)
    if any(value is None for name, value in given.items() if name != "doc_date"):
        raise bad_request()
    managed = {"visibility", "sensitive"} & given.keys()
    if not can_edit(row, actor) or (managed and not can_manage(row, actor)):
        raise forbidden()
    if "visibility" in given and actor.role == "child":
        raise forbidden()
    changed = {name: value for name, value in given.items() if getattr(row, name) != value}
    if changed:
        await documents.change(db, row.id, **changed)
        if "visibility" in changed:
            await shares.recompute_readers(db, [row.id])
            if _REACH[changed["visibility"]] < _REACH[row.visibility]:
                await links.revoke_all(db, row.id)
            await audit.record(
                db,
                "share" if _REACH[changed["visibility"]] else "unshare",
                actor_person_id=actor.id,
                document_id=row.id,
                detail={"visibility": changed["visibility"]},
            )
    answer = await view(db, actor, await readable(db, actor, public_id))
    await db.commit()
    return answer


async def delete_document(db: AsyncSession, actor: Actor, public_id: UUID) -> None:
    """Move a document to the trash and end its links."""
    row = await readable(db, actor, public_id, lock=True)
    if not can_manage(row, actor):
        raise forbidden()
    await documents.change(db, row.id, deleted_at=func.current_timestamp())
    await links.revoke_all(db, row.id)
    await audit.record(db, "delete", actor_person_id=actor.id, document_id=row.id)
    await db.commit()


async def restore_document(db: AsyncSession, actor: Actor, public_id: UUID) -> Document:
    """Take a document back out of the trash."""
    row = await readable(db, actor, public_id, include_deleted=True, lock=True)
    if not can_manage(row, actor):
        # A deleted document is there only for who may restore it.
        raise not_found() if row.deleted_at is not None else forbidden()
    if row.deleted_at is not None:
        await documents.change(db, row.id, deleted_at=None)
        await audit.record(db, "restore", actor_person_id=actor.id, document_id=row.id)
    answer = await view(db, actor, await readable(db, actor, public_id))
    await db.commit()
    return answer


async def reprocess_document(ctx: Context, public_id: UUID) -> Document:
    """Ask the worker to run the pipeline again."""
    row = await readable(ctx.db, ctx.actor, public_id)
    if not can_edit(row, ctx.actor):
        raise forbidden()
    answer = await view(ctx.db, ctx.actor, row)
    await ctx.db.commit()
    try:
        await ctx.resources.queue.send(
            STORE_TASK,
            {"sha256": row.sha256.hex(), "staged": None, "reprocess": True},
            queue=INGEST_QUEUE,
        )
    except QueueUnavailable as error:
        log.error("the queue is unavailable: %s", error)
        raise not_ready() from None
    return answer


async def list_versions(ctx: Context, public_id: UUID, paging: Paging) -> VersionList:
    """A document's contents, newest first."""
    row = await readable(ctx.db, ctx.actor, public_id)
    size = paging.limit or ctx.resources.settings.page_size
    secret = ctx.resources.settings.cursor_secret
    cursor = paging.cursor
    before = None if cursor is None else int(cursors.decode(secret, cursor).get("n", 0))
    found = await documents.versions(ctx.db, row.id, before, size + 1)
    more = len(found) > size
    found = found[:size]
    return VersionList(
        items=[
            Version(
                id=v.public_id,
                version_no=v.version_no,
                filename=v.filename,
                created_at=v.created_at,
                size_bytes=v.size_bytes,
                kind=v.kind,
                current=v.blob_id == row.current_blob_id,
            )
            for v in found
        ],
        next_cursor=cursors.encode(secret, {"n": found[-1].version_no}) if more else None,
    )


async def events(
    resources: Resources, actor: Actor, public_id: UUID
) -> AsyncIterator[DocumentEvent]:
    """The stages each time they change, until the document is ready or failed.

    Each look takes its own short session, and checks access again.
    """
    last: DocumentEvent | None = None
    for _ in range(MAX_EVENTS):
        async with resources.sessions_db() as db:
            row = await documents.get(db, actor.id, public_id)
            if row is None:
                return
            stages = await documents.stages(db, row.current_blob_id)
        now = DocumentEvent(
            state=row.state,
            stages=[
                StageInfo(stage=s.stage, state=s.state, error_code=s.error_code) for s in stages
            ],
        )
        if now != last:
            yield now
            last = now
        if now.state in ("ready", "failed"):
            return
        await asyncio.sleep(EVENT_INTERVAL_S)
