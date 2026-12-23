"""``convert``: a view PDF for what is not one, made by Gotenberg; then ``analyze`` on it."""

from __future__ import annotations

import html
from pathlib import Path

from ...clients.errors import Permanent
from ...services.mail import body_html
from ..context import Context
from ..rows import BlobFacts
from .analyze import read_mail, refresh_pages

# Text is read into memory to make a page of it.
MAX_TEXT_BYTES = 20 * 1024 * 1024
_OFFICE = "application/vnd.openxmlformats-officedocument"
# LibreOffice chooses its reader by the file name; the stored blob has none.
OFFICE_EXTENSIONS = {
    f"{_OFFICE}.wordprocessingml.document": ".docx",
    f"{_OFFICE}.spreadsheetml.sheet": ".xlsx",
    f"{_OFFICE}.presentationml.presentation": ".pptx",
    "application/msword": ".doc",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.ms-powerpoint": ".ppt",
    "application/vnd.oasis.opendocument.text": ".odt",
    "application/vnd.oasis.opendocument.spreadsheet": ".ods",
    "application/vnd.oasis.opendocument.presentation": ".odp",
    "application/rtf": ".rtf",
    "text/rtf": ".rtf",
}
_MARKDOWN = ("text/markdown", "text/x-markdown")
_PAGE = '<!doctype html><html><head><meta charset="utf-8"></head><body>{}</body></html>'


def _text(path: Path) -> bytes:
    if path.stat().st_size > MAX_TEXT_BYTES:
        raise Permanent("too_big")
    return path.read_bytes()


def _plain_page(text: str) -> bytes:
    return _PAGE.format(f'<pre style="white-space: pre-wrap">{html.escape(text)}</pre>').encode()


def _email_body(context: Context, blob: BlobFacts) -> bytes:
    saved = read_mail(context, blob)
    if saved is None:
        raise Permanent("mail_missing")
    body = body_html(context.paths.root, saved)
    if body is not None:
        return body.encode()
    return _plain_page(str(saved.headers.get("subject") or ""))


def run(context: Context, blob: BlobFacts) -> None:
    original = context.paths.blob(blob.hex)
    target = context.paths.view(blob.hex, blob.recipe)
    extension = OFFICE_EXTENSIONS.get(blob.mime)
    if extension is not None:
        context.gotenberg.office_to_pdf(original, extension, target)
    elif blob.kind == "email":
        context.gotenberg.html_to_pdf(_email_body(context, blob), target)
    elif blob.kind != "text":
        raise Permanent("unsupported_format")
    elif blob.mime == "text/html":
        context.gotenberg.html_to_pdf(_text(original), target)
    elif blob.mime in _MARKDOWN:
        context.gotenberg.markdown_to_pdf(_text(original), target)
    else:
        text = _text(original).decode("utf-8", errors="replace")
        context.gotenberg.html_to_pdf(_plain_page(text), target)
    refresh_pages(context, blob)
