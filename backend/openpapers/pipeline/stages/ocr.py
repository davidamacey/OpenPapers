"""``ocr``: a text layer for pages that have none; the result is the view PDF."""

from __future__ import annotations

import os

from ...clients.errors import Permanent
from ..context import Context
from ..rows import BlobFacts
from .analyze import refresh_pages

_HEIC = ("image/heic", "image/heif")


def run(context: Context, blob: BlobFacts) -> None:
    view = context.paths.view(blob.hex, blob.recipe)
    source = context.paths.view_or_original(blob.hex, blob.recipe)
    image = blob.kind == "image" and source != view
    if image and blob.mime in _HEIC:
        # OCRmyPDF cannot read HEIC: the engine's full-size JPEG of it (see the plan, 10.1).
        source = context.paths.derived(blob.hex, blob.recipe) / "source.jpg"
        if not source.exists():
            raise Permanent("heic_not_converted")
    view.parent.mkdir(parents=True, exist_ok=True)
    part = view.with_name("view.ocr.pdf")
    try:
        context.ocr(source, part, image=image, pages=blob.page_count or 1)
        os.replace(part, view)
    finally:
        part.unlink(missing_ok=True)
    refresh_pages(context, blob, after_ocr=True)
