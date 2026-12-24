"""The pairs of alike documents a person may see, and what they make of them.

A pair is found between two contents (``pipeline/stages/classify.py``) and shown only to who reads
a document of each. Making the newer a version of the older never lets anybody read the newer
content who could not before.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import Row, func
from sqlalchemy.ext.asyncio import AsyncSession

from .. import cursors
from ..errors import bad_request, forbidden, not_found
from ..repos import audit, documents, duplicates, links, tags
from ..schemas import tags as wire
from ..schemas.documents import Document
from .context import Context, Paging
from .documents import can_manage, readable, view
from .people import Actor


def _side(row: Row[Any]) -> wire.PairSide:
    return wire.PairSide(
        id=row.public_id, title=row.title, doc_date=row.doc_date, added_at=row.added_at
    )


def _in_order(a: Row[Any], b: Row[Any]) -> tuple[Row[Any], Row[Any]]:
    """Older first: by the documents' dates when both have one, else by when they were added."""
    if a.doc_date and b.doc_date and a.doc_date != b.doc_date:
        return (a, b) if a.doc_date < b.doc_date else (b, a)
    return (a, b) if (a.added_at, a.id) <= (b.added_at, b.id) else (b, a)


def _resolvable(actor: Actor, older: Row[Any], newer: Row[Any]) -> bool:
    return actor.is_admin or older.owner_id == actor.id == newer.owner_id


async def list_duplicates(ctx: Context, paging: Paging) -> wire.DuplicateList:
    size = paging.limit or ctx.resources.settings.page_size
    secret = ctx.resources.settings.cursor_secret
    before = None
    if paging.cursor is not None:
        before = UUID(cursors.decode(secret, paging.cursor).get("p", ""))
    pairs = await duplicates.list_page(ctx.db, ctx.actor.id, before, size + 1)
    more = len(pairs) > size
    pairs = pairs[:size]
    wanted = [key for p in pairs for key in (p.a_document_id, p.b_document_id)]
    found = {d.id: d for d in await duplicates.documents(ctx.db, ctx.actor.id, wanted)}
    items = []
    for pair in pairs:
        older, newer = _in_order(found[pair.a_document_id], found[pair.b_document_id])
        items.append(
            wire.Duplicate(
                id=pair.public_id,
                kind=pair.kind,
                score=pair.score,
                older=_side(older),
                newer=_side(newer),
                can_resolve=_resolvable(ctx.actor, older, newer),
            )
        )
    cursor = cursors.encode(secret, {"p": str(pairs[-1].public_id)}) if more else None
    return wire.DuplicateList(items=items, next_cursor=cursor)


async def _resolving(
    db: AsyncSession, actor: Actor, pair_id: UUID
) -> tuple[Row[Any], Row[Any], Row[Any]]:
    """The pair with its older and newer document, for who may decide about it."""
    pair = await duplicates.get(db, actor.id, pair_id)
    if pair is None:
        raise not_found()
    found = await duplicates.documents(db, actor.id, [pair.a_document_id, pair.b_document_id])
    by_id = {d.id: d for d in found}
    older, newer = _in_order(by_id[pair.a_document_id], by_id[pair.b_document_id])
    if not _resolvable(actor, older, newer):
        raise forbidden()
    return pair, older, newer


async def dismiss(db: AsyncSession, actor: Actor, pair_id: UUID) -> None:
    """Keep both, and do not ask again."""
    pair, _, _ = await _resolving(db, actor, pair_id)
    await duplicates.set_state(db, pair.id, "dismissed")
    await db.commit()


async def make_version(db: AsyncSession, actor: Actor, pair_id: UUID) -> Document:
    """The older document takes the newer content as a version; the newer goes to the trash."""
    pair, older_seen, newer_seen = await _resolving(db, actor, pair_id)
    older = await readable(db, actor, older_seen.public_id, lock=True)
    newer = await readable(db, actor, newer_seen.public_id, lock=True)
    if not (can_manage(older, actor) and can_manage(newer, actor)):
        raise forbidden()
    if older.owner_id != newer.owner_id or "email" in (older.kind, newer.kind):
        raise bad_request("These two cannot be made into versions of one document.")
    if await duplicates.widens(db, older.id, newer.id):
        raise bad_request(
            "More people can read the older document than the newer one. "
            "Share them the same way first."
        )
    name = await documents.filename(db, newer.id, newer.current_blob_id)
    number = await documents.next_version_no(db, older.id)
    version = documents.NewVersion(newer.current_blob_id, name or newer.title, actor.id, number)
    await documents.add_version(db, older.id, version)
    await tags.put(db, [older.id], [t.id for t in await tags.of_document(db, newer.id)])
    await documents.change(
        db,
        older.id,
        current_blob_id=newer.current_blob_id,
        doc_date=newer.doc_date or older.doc_date,
        sensitive=older.sensitive or newer.sensitive,
    )
    await documents.change(db, newer.id, deleted_at=func.current_timestamp())
    await links.revoke_all(db, newer.id)
    await audit.record(db, "delete", actor_person_id=actor.id, document_id=newer.id)
    await duplicates.set_state(db, pair.id, "accepted")
    answer = await view(db, actor, await readable(db, actor, older.public_id))
    await db.commit()
    return answer
