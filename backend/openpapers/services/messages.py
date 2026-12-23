"""One e-mail as a person reads it: its headers, its body and what was attached."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any
from uuid import UUID

from ..clients.errors import Permanent
from ..errors import not_found, not_ready
from ..repos import documents
from ..schemas.email import Attachment, Email, Header
from . import mail_html
from .context import Context
from .documents import readable
from .mail import body_html, load_mail

log = logging.getLogger(__name__)

# What the pipeline makes documents of (plan section 10.2).
MAX_ATTACHMENTS = 200
_HEADERS = (("from", "From"), ("to", "To"), ("cc", "Cc"), ("date", "Date"), ("subject", "Subject"))


def _headers(stored: dict[str, Any]) -> list[Header]:
    shown = []
    for name, label in _HEADERS:
        value = stored.get(name)
        if isinstance(value, list):
            value = ", ".join(value)
        if value:
            shown.append(Header(label=label, value=str(value)))
    return shown


def _read(store: Path, sha256: bytes, recipe: int) -> tuple[list[Header], str | None, str]:
    """Headers, safe HTML and words; reads files, so it runs off the event loop."""
    mail = load_mail(store, sha256, recipe)
    if mail is None:
        raise not_ready()
    try:
        body = body_html(store, mail)
    except Permanent as error:
        log.warning("an e-mail body is not shown: %s", error.code)
        body = None
    if body is None:
        return _headers(mail.headers), None, ""
    try:
        safe, words = mail_html.clean(body)
    except ImportError:
        log.error("the HTML sanitiser is not installed")
        raise not_ready() from None
    return _headers(mail.headers), safe, words


async def email_of(ctx: Context, public_id: UUID) -> Email:
    """404 for what is not an e-mail or not this person's; 503 before it has been read."""
    row = await readable(ctx.db, ctx.actor, public_id)
    if row.kind != "email":
        raise not_found()
    found = await documents.attachments(ctx.db, ctx.actor.id, row.id, MAX_ATTACHMENTS)
    # The connection goes back to the pool before any file is read.
    await ctx.db.commit()
    store = ctx.resources.settings.store_dir
    headers, safe, words = await asyncio.to_thread(_read, store, row.sha256, row.recipe)
    return Email(
        headers=headers,
        body_html=safe,
        body_text=words,
        attachments=[
            Attachment(id=a.public_id, filename=a.title, mime=a.mime, size_bytes=a.size_bytes)
            for a in found
        ],
    )
