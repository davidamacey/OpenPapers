"""``analyze``: pages, text geometry and images of a blob or its view PDF; e-mails are unpacked and
spreadsheets get their grid."""

from __future__ import annotations

import logging
from dataclasses import replace

from ...clients.engine_models import Attachment, PageSummary
from ...clients.errors import Permanent
from ...services.formats import SPREADSHEET_MIMES
from ...services.mail import StoredAttachment, StoredMail, load_mail, save_mail
from ..context import Context
from ..flow import advance
from ..rows import DONE, AttachmentBlob, BlobFacts, PageRow

log = logging.getLogger(__name__)

# E-mail attachments (plan 10.2).
MAX_ATTACHMENTS = 200
MAX_DEPTH = 3


def _page_row(page: PageSummary, before: PageRow | None, *, after_ocr: bool) -> PageRow:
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
        rows[0] = replace(rows[0], phash=result.phash)
    context.records.replace_pages(blob.id, rows)


def read_mail(context: Context, blob: BlobFacts) -> StoredMail | None:
    """What ``unpack`` saved about an e-mail."""
    return load_mail(context.paths.root, blob.sha256, blob.recipe)


def _placed(context: Context, attachment: Attachment) -> StoredAttachment:
    """The type and size of an attachment that ``mail`` put into the store.

    ``store`` on a placed file tells both, and refuses some files (an encrypted one): those stay
    "other", and their own ``analyze`` records why.
    """
    path = context.paths.blob(attachment.sha256)
    try:
        stored = context.engine.store(path)
        mime, kind, size = stored.mime, stored.kind.value, stored.size
    except Permanent as error:
        if error.code.startswith("engine_"):
            raise
        mime, kind, size = attachment.mime, "other", path.stat().st_size
    # A message with few header lines looks like text; the e-mail that carried it says what it is.
    if attachment.mime == "message/rfc822":
        mime, kind = attachment.mime, "email"
    return StoredAttachment(
        sha256=attachment.sha256,
        filename=attachment.filename,
        mime=mime,
        kind=kind,
        size=size,
    )


def link_attachments(context: Context, blob: BlobFacts) -> None:
    """A child document for each attachment of every document that holds the e-mail."""
    saved = read_mail(context, blob)
    if saved is None or context.records.attachment_depth(blob.id, MAX_DEPTH) >= MAX_DEPTH:
        return
    records = context.records
    for found in saved.attachments:
        child_id = records.link_attachment(
            blob.id,
            AttachmentBlob(
                bytes.fromhex(found.sha256), found.size, found.mime, found.kind, found.filename
            ),
        )
        # A purge that deletes originals may have taken these bytes while no row named them; the
        # e-mail still holds them, and unpacking it places what is missing.
        if not context.paths.blob(found.sha256).exists():
            context.engine.mail(blob.hex)
        if not records.runs(child_id):
            records.finish(child_id, "store", DONE)
            advance(context, child_id)


def unpack_email(context: Context, blob: BlobFacts) -> None:
    """Headers, body and attachments, saved next to the other derived files."""
    mail = context.engine.mail(blob.hex)
    saved = StoredMail(
        # The wire names: "from" is not a Python name.
        headers=mail.headers.model_dump(by_alias=True),
        body_html_path=mail.body_html_path,
        attachments=[_placed(context, a) for a in mail.attachments[:MAX_ATTACHMENTS]],
    )
    save_mail(context.paths.root, blob.sha256, blob.recipe, saved)
    link_attachments(context, blob)


def make_grid(context: Context, blob: BlobFacts) -> None:
    """The viewer's grid of a spreadsheet. A workbook the engine cannot read still has its view PDF,
    so that does not fail the document."""
    try:
        context.engine.sheet(blob.hex, blob.recipe)
    except Permanent as error:
        log.warning("no grid for blob %s: %s", blob.id, error.code)


def run(context: Context, blob: BlobFacts) -> None:
    refresh_pages(context, blob)
    if blob.mime in SPREADSHEET_MIMES:
        make_grid(context, blob)
    if blob.kind == "email":
        unpack_email(context, blob)
