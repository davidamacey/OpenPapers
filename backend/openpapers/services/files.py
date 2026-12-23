"""A document's bytes and page images, as paths under the store with their headers."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from ..errors import not_found, not_ready
from ..repos import documents, pages
from .context import Context
from .documents import readable_content

Variant = Literal["original", "view"]
ImageSize = Literal["thumb", "page"]
# A stored file is shown as data: never sniffed into something else, never run.
PROTECT = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}


@dataclass(frozen=True)
class StoredFile:
    """What a route sends."""

    path: Path
    media_type: str
    headers: Mapping[str, str]


def blob_path(store: Path, sha256: bytes) -> Path:
    """Where the original of a content lives (plan section 8)."""
    name = sha256.hex()
    return store / "blobs" / "sha256" / name[:2] / name[2:4] / name


def derived_dir(store: Path, sha256: bytes, recipe: int) -> Path:
    """Where everything made from a content lives."""
    return store / "derived" / sha256.hex() / f"r{recipe}"


def disposition(media_type: str, filename: str) -> str:
    """Inline for PDFs and raster images; everything else is downloaded."""
    inline = media_type == "application/pdf" or (
        media_type.startswith("image/") and media_type != "image/svg+xml"
    )
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename*=utf-8''{quote(filename, safe='')}"


async def _first_file(*candidates: Path) -> Path:
    for path in candidates:
        if await asyncio.to_thread(path.is_file):
            return path
    # The worker has not placed or made it yet.
    raise not_ready()


async def document_file(ctx: Context, public_id: UUID, variant: Variant) -> StoredFile:
    """The original, or the view PDF (the original itself when that is a PDF with text)."""
    row = await readable_content(ctx.db, ctx.actor, public_id)
    name = await documents.filename(ctx.db, row.id, row.current_blob_id) or row.title
    await ctx.db.commit()
    store = ctx.resources.settings.store_dir
    original = blob_path(store, row.sha256)
    if variant == "original":
        path, media_type = await _first_file(original), row.mime
    else:
        candidates = [derived_dir(store, row.sha256, row.recipe) / "view.pdf"]
        if row.mime == "application/pdf":
            candidates.append(original)
        path, media_type = await _first_file(*candidates), "application/pdf"
        name = f"{Path(name).stem}.pdf"
    headers = {
        **PROTECT,
        "Content-Disposition": disposition(media_type, name),
        "Cache-Control": "private, no-cache",
    }
    return StoredFile(path, media_type, headers)


async def page_image(ctx: Context, public_id: UUID, page_no: int, size: ImageSize) -> StoredFile:
    """One page's JPEG; its ETag changes with the content and the recipe."""
    row = await readable_content(ctx.db, ctx.actor, public_id)
    if not await pages.exists(ctx.db, row.current_blob_id, page_no):
        raise not_found()
    await ctx.db.commit()
    folder = "thumbs" if size == "thumb" else "pages"
    base = derived_dir(ctx.resources.settings.store_dir, row.sha256, row.recipe)
    path = await _first_file(base / folder / f"{page_no}.jpg")
    headers = {
        **PROTECT,
        "Cache-Control": "private, max-age=86400",
        "ETag": f'"{row.sha256.hex()}-r{row.recipe}-{size}-{page_no}"',
    }
    return StoredFile(path, "image/jpeg", headers)
