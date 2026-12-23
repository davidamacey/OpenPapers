"""``ocr``: a text layer for pages that have none; the result is the view PDF."""

from __future__ import annotations

import os
import time
from pathlib import Path

from ...clients.errors import Permanent, Waiting
from ...ocr_plugin import SIDECAR
from ..context import Context, OcrGate
from ..rows import BlobFacts
from .analyze import refresh_pages

_HEIC = ("image/heic", "image/heif")
# When the wait for the graphics card began: this file's time of change.
_WAITING = "ocr_waiting"


def _waited_long_enough(marker: Path, gate: OcrGate) -> bool:
    if not marker.exists():
        return False
    return time.time() - marker.stat().st_mtime >= gate.max_wait.total_seconds()


def _read(context: Context, blob: BlobFacts, source: Path, part: Path, *, image: bool) -> None:
    """The configured engine, or the fallback once the wait for its card is over (plan 10.3)."""
    pages = blob.page_count or 1
    gate = context.ocr_gate
    if gate is None:
        # An engine without scores leaves none of an earlier one's behind.
        part.with_name(SIDECAR).unlink(missing_ok=True)
        context.ocr(source, part, image=image, pages=pages)
        return
    marker = part.with_name(_WAITING)
    if not _waited_long_enough(marker, gate):
        try:
            if not gate.interactive(blob.id) and gate.reserved():
                raise Waiting("gpu_reserved")
            context.ocr(source, part, image=image, pages=pages)
            marker.unlink(missing_ok=True)
            return
        except Waiting:
            if gate.max_wait:
                if not marker.exists():
                    marker.touch()
                raise
    part.with_name(SIDECAR).unlink(missing_ok=True)
    context.ocr_fallback(source, part, image=image, pages=pages)
    marker.unlink(missing_ok=True)


def run(context: Context, blob: BlobFacts) -> None:
    view = context.paths.view(blob.hex, blob.recipe)
    source = context.paths.view_or_original(blob.hex, blob.recipe)
    image = blob.kind == "image" and source != view
    if image and blob.mime in _HEIC:
        # OCRmyPDF cannot read HEIC: the engine's full-size JPEG of it (see the plan, 10.1).
        source = context.paths.derived(blob.hex, blob.recipe) / "image.jpg"
        if not source.exists():
            raise Permanent("heic_not_converted")
    view.parent.mkdir(parents=True, exist_ok=True)
    part = view.with_name("view.ocr.pdf")
    try:
        _read(context, blob, source, part, image=image)
        os.replace(part, view)
    finally:
        part.unlink(missing_ok=True)
    refresh_pages(context, blob, after_ocr=True)
