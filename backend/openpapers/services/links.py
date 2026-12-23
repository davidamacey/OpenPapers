"""Share links (D10): who manages a document makes them; a guest opens one and reads for an hour.

The token is 32 random bytes and only its hash is kept. A link always ends; narrowing the
document's visibility, trashing it, or its maker losing access ends it early.
"""

from __future__ import annotations

import asyncio
import hashlib
import secrets
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Row
from sqlalchemy.ext.asyncio import AsyncSession

from .. import cursors
from ..auth.local import check_password, hash_password
from ..errors import PapersError, bad_request, forbidden, not_found
from ..repos import audit, documents, links
from ..resources import Resources
from ..schemas.links import (
    GuestDocument,
    Link,
    LinkCreated,
    LinkIn,
    LinkList,
    LinkSession,
)
from .context import Context, Paging
from .documents import can_manage, readable
from .files import ImageSize, StoredFile, Variant, stored_file, stored_image
from .pages import page_list
from .people import Actor

_TOKEN_BYTES = 32


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def create_link(ctx: Context, public_id: UUID, body: LinkIn) -> LinkCreated:
    """A new link, for who manages the document; never for Kids."""
    db, actor = ctx.db, ctx.actor
    longest = ctx.resources.settings.link_max_days
    if body.expires_in_days > longest:
        raise bad_request(f"A link may work for at most {longest} days.")
    passphrase = None
    if body.passphrase is not None:
        passphrase = await asyncio.to_thread(hash_password, body.passphrase.get_secret_value())
    row = await readable(db, actor, public_id, lock=True)
    if actor.role == "child" or not can_manage(row, actor):
        raise forbidden()
    token = secrets.token_urlsafe(_TOKEN_BYTES)
    now = datetime.now(UTC)
    new = links.NewLink(
        document_id=row.id,
        token_sha256=_hash(token),
        created_at=now,
        expires_at=now + timedelta(days=body.expires_in_days),
        passphrase_argon2=passphrase,
        allow_download=body.allow_download,
        max_uses=body.max_uses,
        created_by=actor.id,
    )
    link_id = await links.add(db, new)
    await audit.record(
        db,
        "link_create",
        actor_person_id=actor.id,
        document_id=row.id,
        detail={"link": str(link_id)},
    )
    await db.commit()
    return LinkCreated(id=link_id, token=token, expires_at=new.expires_at)


async def list_links(ctx: Context, paging: Paging) -> LinkList:
    """The links the person made, newest first."""
    secret = ctx.resources.settings.cursor_secret
    size = paging.limit or ctx.resources.settings.page_size
    after = None
    if paging.cursor is not None:
        payload = cursors.decode(secret, paging.cursor)
        if "l" not in payload:
            raise bad_request("That page cursor is not valid.")
        after = links.After(datetime.fromisoformat(payload["v"]), UUID(payload["l"]))
    found = await links.mine(ctx.db, ctx.actor.id, datetime.now(UTC), after, size + 1)
    more = len(found) > size
    found = found[:size]
    cursor = None
    if more:
        last = found[-1]
        payload = {"v": last.created_at.isoformat(), "l": str(last.public_id)}
        cursor = cursors.encode(secret, payload)
    return LinkList(
        items=[
            Link(
                id=row.public_id,
                document_id=row.document_public_id,
                title=row.title,
                created_at=row.created_at,
                expires_at=row.expires_at,
                uses=row.uses,
                max_uses=row.max_uses,
                allow_download=row.allow_download,
                passphrase=row.passphrase,
                ended=row.ended,
            )
            for row in found
        ],
        next_cursor=cursor,
    )


async def revoke_link(db: AsyncSession, actor: Actor, link_id: UUID) -> None:
    """End a link: its maker, or who manages the document."""
    row = await links.one(db, actor.id, link_id)
    if row is None:
        raise not_found()
    if row.created_by != actor.id and not can_manage(row, actor):
        raise forbidden()
    if row.revoked_at is None:
        await links.revoke(db, row.id)
        await audit.record(
            db,
            "link_revoke",
            actor_person_id=actor.id,
            document_id=row.document_id,
            detail={"link": str(link_id)},
        )
    await db.commit()


async def _live(db: AsyncSession, token_sha256: bytes) -> Row[Any]:
    row = await links.live(db, token_sha256, datetime.now(UTC))
    if row is None:
        raise not_found()
    return row


async def _opened(db: AsyncSession, row: Row[Any], **detail: str) -> None:
    await audit.record(
        db,
        "link_open",
        actor_person_id=None,
        document_id=row.id,
        detail={"link": str(row.link_public_id), **detail},
    )
    await db.commit()


async def open_link(
    db: AsyncSession,
    resources: Resources,
    token: str,
    passphrase: str | None,
    client: str,
) -> LinkSession:
    """Exchange a link's token, and its passphrase, for a guest's session. Every try counts
    against the client; every try on a live link is audited."""
    wait = await resources.logins.open_link(client)
    if wait is not None:
        raise PapersError(429, "rate_limited", "Too many tries. Wait a moment.", retry_after=wait)
    digest = _hash(token)
    row = await _live(db, digest)
    # The connection goes back to the pool while argon2 works.
    await db.commit()
    stored = row.passphrase_argon2
    if stored is not None and not await check_password(stored, passphrase or ""):
        await _opened(db, row, outcome="refused")
        raise PapersError(403, "forbidden", "That passphrase is not right.")
    # The session first: a Redis that is down must not use the link up.
    sessions = resources.link_sessions
    session, expires_at = await sessions.put(digest.hex())
    if not await links.use(db, row.link_id, datetime.now(UTC)):
        await sessions.end(session)
        raise not_found()
    await _opened(db, row)
    return LinkSession(token=session, expires_at=expires_at)


@dataclass(frozen=True)
class Guest:
    """A guest's request: the link's token from the path and the session from the cookie."""

    db: AsyncSession
    resources: Resources
    token: str
    session: str | None


async def _held(guest: Guest) -> Row[Any]:
    """The live link this guest has opened, or 404."""
    digest = _hash(guest.token)
    sessions = guest.resources.link_sessions
    held = await sessions.value(guest.session) if guest.session else None
    if held != digest.hex():
        raise not_found()
    return await _live(guest.db, digest)


async def guest_document(guest: Guest, paging: Paging) -> GuestDocument:
    """The title and the pages."""
    row = await _held(guest)
    secret = guest.resources.settings.cursor_secret
    pages = await page_list(guest.db, secret, row.current_blob_id, paging)
    return GuestDocument(title=row.title, allow_download=row.allow_download, pages=pages)


async def guest_file(guest: Guest, variant: Variant, *, from_start: bool) -> StoredFile:
    """The file, when the link allows a download."""
    row = await _held(guest)
    if not row.allow_download:
        raise forbidden()
    name = await documents.filename(guest.db, row.id, row.current_blob_id) or row.title
    await guest.db.commit()
    found = await stored_file(guest.resources.settings.store_dir, row, name, variant)
    if from_start:
        await audit.record(
            guest.db,
            "download",
            actor_person_id=None,
            document_id=row.id,
            detail={"link": str(row.link_public_id)},
        )
        await guest.db.commit()
    return found


async def guest_page_image(guest: Guest, page_no: int, size: ImageSize) -> StoredFile:
    """One page as a picture, never kept by a cache without asking again."""
    row = await _held(guest)
    store = guest.resources.settings.store_dir
    found = await stored_image(guest.db, store, row, page_no, size)
    return replace(found, headers={**found.headers, "Cache-Control": "private, no-cache"})
