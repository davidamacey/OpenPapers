"""A file streamed to ``staging/``, recorded, and handed to the worker.

The body is parsed as it arrives (https://multipart.fastapiexpert.com/), so that a large file is
neither held in memory nor spooled outside the store.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import IO, Any
from uuid import UUID

from python_multipart.exceptions import FormParserError
from python_multipart.multipart import MultipartParser, parse_options_header
from sqlalchemy import Row

from ..errors import PapersError, bad_request, forbidden, not_ready
from ..queue import INGEST_QUEUE, STORE_TASK, QueueUnavailable
from ..repos import documents, shares, tags
from ..resources import Resources
from ..schemas.documents import UploadResult, Visibility
from .context import Context
from .documents import can_edit, readable, view
from .tags import resolve as resolve_tags

log = logging.getLogger(__name__)

# Boundaries and part headers around the file.
_OVERHEAD_BYTES = 64 * 1024
_MAX_NAME_CHARS = 255
_FIELD = b"file"


@dataclass(frozen=True)
class Upload:
    """The body of an upload request, unread."""

    content_type: str
    content_length: int | None
    body: AsyncIterator[bytes]


@dataclass(frozen=True)
class Staged:
    """A received file."""

    path: Path
    sha256: bytes
    size: int
    filename: str


def _too_large() -> PapersError:
    return PapersError(413, "too_large", "That file is too large.")


def clean_filename(raw: str) -> str:
    """The last part of a name, without control characters; a fallback when nothing is left."""
    name = PurePosixPath(raw.replace("\\", "/")).name
    name = "".join(c for c in name if c.isprintable()).strip().lstrip(".")
    return name[-_MAX_NAME_CHARS:] or "document"


@dataclass
class _FilePart:
    """What the parser has seen of the one ``file`` part."""

    pending: list[bytes] = field(default_factory=list)
    filename: str | None = None
    reading: bool = False
    seen: int = 0
    finished: bool = False
    _header: bytearray = field(default_factory=bytearray)
    _value: bytearray = field(default_factory=bytearray)
    _disposition: bytes = b""

    def on_part_begin(self) -> None:
        self._disposition = b""

    def on_header_field(self, data: bytes, start: int, end: int) -> None:
        self._header += data[start:end]

    def on_header_value(self, data: bytes, start: int, end: int) -> None:
        self._value += data[start:end]

    def on_header_end(self) -> None:
        if self._header.lower() == b"content-disposition":
            self._disposition = bytes(self._value)
        self._header.clear()
        self._value.clear()

    def on_headers_finished(self) -> None:
        _, options = parse_options_header(self._disposition)
        name = options.get(b"filename")
        if options.get(b"name") != _FIELD or name is None:
            return
        self.seen += 1
        self.reading = self.seen == 1
        if self.reading:
            self.filename = clean_filename(name.decode("utf-8", errors="replace"))

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        if self.reading:
            self.pending.append(data[start:end])

    def on_part_end(self) -> None:
        if self.reading:
            self.finished = True
        self.reading = False


def _write(out: IO[bytes], digest: hashlib._Hash, pieces: list[bytes]) -> None:
    for piece in pieces:
        digest.update(piece)
        out.write(piece)


async def receive(upload: Upload, staging: Path, max_bytes: int) -> Staged:
    """Stream the one file to ``staging/<uuid>.part``; nothing stays behind a refusal."""
    kind, options = parse_options_header(upload.content_type)
    boundary = options.get(b"boundary")
    if kind != b"multipart/form-data" or not boundary:
        raise bad_request("Send one file as multipart/form-data.")
    if upload.content_length is not None and upload.content_length > max_bytes + _OVERHEAD_BYTES:
        raise _too_large()
    part = _FilePart()
    parser = MultipartParser(
        boundary,
        {
            "on_part_begin": part.on_part_begin,
            "on_header_field": part.on_header_field,
            "on_header_value": part.on_header_value,
            "on_header_end": part.on_header_end,
            "on_headers_finished": part.on_headers_finished,
            "on_part_data": part.on_part_data,
            "on_part_end": part.on_part_end,
        },
    )
    path = staging / f"{uuid.uuid4()}.part"
    digest = hashlib.sha256()
    size = 0
    received = 0
    out = await asyncio.to_thread(path.open, "xb")
    kept = False
    try:
        async for chunk in upload.body:
            received += len(chunk)
            if received > max_bytes + _OVERHEAD_BYTES:
                raise _too_large()
            parser.write(chunk)
            pieces, part.pending = part.pending, []
            size += sum(map(len, pieces))
            if size > max_bytes:
                raise _too_large()
            await asyncio.to_thread(_write, out, digest, pieces)
        parser.finalize()
        if part.seen != 1 or not part.finished or part.filename is None or size == 0:
            raise bad_request("Send one file as multipart/form-data.")
        kept = True
    except FormParserError:
        raise bad_request("Send one file as multipart/form-data.") from None
    finally:
        await asyncio.to_thread(out.close)
        if not kept:
            await asyncio.to_thread(path.unlink, missing_ok=True)
    return Staged(path, digest.digest(), size, part.filename)


async def _receive_into_store(resources: Resources, upload: Upload) -> Staged:
    staging = resources.settings.store_dir / "staging"
    try:
        await asyncio.to_thread(staging.mkdir, exist_ok=True)
        return await receive(upload, staging, resources.settings.max_upload_mb * 1024 * 1024)
    except OSError as error:
        log.error("the store cannot be written: %s", type(error).__name__)
        raise not_ready() from None


async def _drop(staged: Staged) -> None:
    await asyncio.to_thread(staged.path.unlink, missing_ok=True)


async def _queue(resources: Resources, staged: Staged, blob: Row[Any]) -> None:
    """A blob already being handled needs no second run; its staged copy goes. An e-mail goes to
    the worker all the same: this document needs its attachments made."""
    if blob.state not in ("new", "failed") and blob.kind != "email":
        await _drop(staged)
        return
    await resources.queue.send(
        STORE_TASK,
        {"sha256": staged.sha256.hex(), "staged": staged.path.name},
        queue=INGEST_QUEUE,
    )


async def upload_document(
    ctx: Context,
    upload: Upload,
    *,
    visibility: Visibility,
    keep_both: bool,
    tag_ids: Sequence[UUID] = (),
) -> UploadResult:
    """A new document from a file. 409 when this person already holds the same bytes."""
    db, resources, actor = ctx.db, ctx.resources, ctx.actor
    if actor.role == "child" and visibility == "family":
        raise forbidden()
    # Refused before the body is read.
    chosen = [t.id for t in await resolve_tags(db, tag_ids)]
    await db.commit()
    staged = await _receive_into_store(resources, upload)
    try:
        blob = await documents.ensure_blob(db, staged.sha256, staged.size)
        held = await documents.held_by(db, actor.id, blob.id)
        if held is not None and not keep_both:
            existing = await view(db, actor, await readable(db, actor, held))
            raise PapersError(
                409,
                "duplicate",
                "You already have this file.",
                extra={"document": existing.model_dump(mode="json")},
            )
        title = PurePosixPath(staged.filename).stem or staged.filename
        new = documents.NewDocument(
            owner_id=actor.id,
            source_id=await documents.upload_source_id(db),
            title=title,
            blob_id=blob.id,
            visibility=visibility,
            filename=staged.filename,
        )
        document_id, public_id = await documents.create(db, new)
        await shares.recompute_readers(db, [document_id])
        await tags.put(db, [document_id], chosen)
        created = await view(db, actor, await readable(db, actor, public_id))
        await db.commit()
    except BaseException:
        await db.rollback()
        await _drop(staged)
        raise
    try:
        await _queue(resources, staged, blob)
    except QueueUnavailable as error:
        log.error("the queue is unavailable: %s", error)
        await documents.discard(db, document_id, blob.id)
        await db.commit()
        await _drop(staged)
        raise not_ready() from None
    return UploadResult(document=created, state=created.state)


async def upload_version(ctx: Context, public_id: UUID, upload: Upload) -> UploadResult:
    """A new content for a document, processed like an upload."""
    db, resources, actor = ctx.db, ctx.resources, ctx.actor
    # Refused before the body is read.
    if not can_edit(await readable(db, actor, public_id), actor):
        raise forbidden()
    await db.commit()
    staged = await _receive_into_store(resources, upload)
    try:
        row = await readable(db, actor, public_id, lock=True)
        if not can_edit(row, actor):
            raise forbidden()
        blob = await documents.ensure_blob(db, staged.sha256, staged.size)
        if blob.id == row.current_blob_id:
            raise PapersError(409, "duplicate", "That is the current version already.")
        number = await documents.next_version_no(db, row.id)
        version = documents.NewVersion(blob.id, staged.filename, actor.id, number)
        await documents.add_version(db, row.id, version)
        await documents.change(db, row.id, current_blob_id=blob.id)
        changed = await view(db, actor, await readable(db, actor, public_id))
        await db.commit()
    except BaseException:
        await db.rollback()
        await _drop(staged)
        raise
    try:
        await _queue(resources, staged, blob)
    except QueueUnavailable as error:
        # The version stays: the worker's sweep of new blobs cannot find a removed file.
        log.error("the queue is unavailable: %s", error)
        raise not_ready() from None
    return UploadResult(document=changed, state=changed.state)
