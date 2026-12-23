"""``analyze``: pages, text geometry and images of a blob or its view PDF; e-mails are unpacked."""

from __future__ import annotations

import json
from typing import Any

from ...clients.engine import Attachment, EnginePage
from ...clients.errors import Permanent
from ..context import Context
from ..flow import advance
from ..paths import write_atomic
from ..rows import DONE, AttachmentBlob, BlobFacts, PageRow

# E-mail attachments (plan 10.2).
MAX_ATTACHMENTS = 200
MAX_DEPTH = 3


def _signed64(phash: int | str | None) -> int | None:
    """A 64-bit perceptual hash (hexadecimal or unsigned) as PostgreSQL's signed bigint."""
    if phash is None:
        return None
    value = int(phash, 16) if isinstance(phash, str) else phash
    return value - (1 << 64) if value >= 1 << 63 else value


def _page_row(page: EnginePage, before: PageRow | None, *, after_ocr: bool) -> PageRow:
    source = "pdf" if page.has_text else "none"
    state = "not_needed" if page.has_text else "pending"
    if after_ocr:
        read = before is not None and before.ocr_state == "pending"
        source = "ocr" if read and page.has_text else source
        state = "done" if read else "not_needed"
    return PageRow(page.n, page.w_pt, page.h_pt, page.rotation, source, state)


def refresh_pages(context: Context, blob: BlobFacts, *, after_ocr: bool = False) -> None:
    """Ask the engine about the view PDF (or the original) and save its pages."""
    source_view = context.paths.view(blob.hex, blob.recipe).exists()
    result = context.engine.analyze(blob.hex, blob.recipe, source_view=source_view)
    if len(result.pages) > context.max_pages:
        raise Permanent("too_many_pages")
    before = {page.page_no: page for page in context.records.pages(blob.id)}
    rows = [_page_row(page, before.get(page.n), after_ocr=after_ocr) for page in result.pages]
    if rows:
        rows[0] = PageRow(**{**rows[0].__dict__, "phash": _signed64(result.phash)})
    context.records.replace_pages(blob.id, rows)


def read_mail(context: Context, blob: BlobFacts) -> dict[str, Any] | None:
    """What ``unpack`` saved about an e-mail."""
    path = context.paths.mail(blob.hex, blob.recipe)
    if not path.exists():
        return None
    saved: dict[str, Any] = json.loads(path.read_bytes())
    return saved


def _placed(context: Context, attachment: Attachment) -> dict[str, Any]:
    # ``store`` on a file that is already placed tells its type and size.
    stored = context.engine.store(context.paths.blob(attachment.sha256))
    return {
        "sha256": attachment.sha256,
        "filename": attachment.filename,
        "mime": stored.mime,
        "kind": stored.kind,
        "size": stored.size,
    }


def link_attachments(context: Context, blob: BlobFacts) -> None:
    """A child document for each attachment of every document that holds the e-mail."""
    saved = read_mail(context, blob)
    if saved is None or context.records.attachment_depth(blob.id, MAX_DEPTH) >= MAX_DEPTH:
        return
    records = context.records
    for found in saved["attachments"]:
        child_id = records.link_attachment(
            blob.id,
            AttachmentBlob(
                bytes.fromhex(found["sha256"]),
                found["size"],
                found["mime"],
                found["kind"],
                found["filename"],
            ),
        )
        if not records.runs(child_id):
            records.finish(child_id, "store", DONE)
            advance(context, child_id)


def unpack_email(context: Context, blob: BlobFacts) -> None:
    """Headers, body and attachments, saved next to the other derived files."""
    mail = context.engine.mail(blob.hex)
    saved = {
        "headers": mail.headers,
        "body_html_path": mail.body_html_path,
        "attachments": [_placed(context, a) for a in mail.attachments[:MAX_ATTACHMENTS]],
    }
    write_atomic(context.paths.mail(blob.hex, blob.recipe), json.dumps(saved).encode())
    link_attachments(context, blob)


def run(context: Context, blob: BlobFacts) -> None:
    refresh_pages(context, blob)
    if blob.kind == "email":
        unpack_email(context, blob)
