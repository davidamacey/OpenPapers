"""``chunk``: Docling's document, or the engine's lines, into chunks with anchors (plan 12.1).

A format nothing else reads is chunked from Tika's text instead (``fallback``).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from docling_core.types.doc.document import DoclingDocument

from ...clients.errors import Permanent
from .. import codec
from ..anchors import WHOLE_PAGE, chunk_document
from ..context import Context
from ..geometry import Geometry, document_from_geometry
from ..rows import BlobFacts, ChunkRow
from . import fallback
from .analyze import read_mail

_HEADERS = ("from", "to", "date", "subject")


def _document(context: Context, blob: BlobFacts) -> DoclingDocument:
    docling = context.paths.docling(blob.hex, blob.recipe)
    if docling.exists():
        return DoclingDocument.model_validate_json(codec.decompress(docling.read_bytes()))
    geometry = context.paths.geometry(blob.hex, blob.recipe)
    if not geometry.exists():
        raise Permanent("no_geometry")
    raw = codec.decompress(geometry.read_bytes())
    return document_from_geometry(Geometry.model_validate_json(raw))


def _header_chunk(context: Context, headers: dict[str, Any]) -> ChunkRow | None:
    # ``to`` is a list of addresses; the others are one value each.
    lines = [
        f"{name.title()}: {', '.join(value) if isinstance(value, list) else value}"
        for name in _HEADERS
        if (value := headers.get(name))
    ]
    if not lines:
        return None
    text = "\n".join(lines)
    element = {"text": text, "page": 1, "box": WHOLE_PAGE}
    tokens = context.tokenizer().count_tokens(text)
    return ChunkRow(0, "email_header", "", 1, 1, [element], text, tokens)


def run(context: Context, blob: BlobFacts) -> None:
    if blob.kind == "other" and context.tika is not None:
        fallback.run(context, blob)
        return
    rows = chunk_document(_document(context, blob), context.tokenizer())
    saved = read_mail(context, blob) if blob.kind == "email" else None
    if saved is not None and (header := _header_chunk(context, saved.headers)) is not None:
        rows.insert(0, header)
    numbered = [replace(row, ordinal=i) for i, row in enumerate(rows)]
    context.records.replace_chunks(blob.id, blob.recipe, numbered)
