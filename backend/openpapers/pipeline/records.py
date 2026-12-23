"""What the stages read and write, as one interface, and its database form.

Each method is one short transaction: none is held while a program or a service works.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Concatenate, ParamSpec, Protocol, TypeVar

from sqlalchemy.orm import Session, sessionmaker

from ..repos import audit, blobs, chunks, household, links, processing, trash
from .rows import (
    AttachmentBlob,
    BlobFacts,
    ChunkRow,
    Outcome,
    PageRow,
    PendingChunk,
    Purged,
)

Arguments = ParamSpec("Arguments")
Answer = TypeVar("Answer")
Limits = Mapping[str, timedelta]


class Records(Protocol):
    """The pipeline's view of the database."""

    def blob(self, blob_id: int) -> BlobFacts | None: ...
    def blob_by_sha256(self, sha256: bytes) -> BlobFacts | None: ...
    def set_content(self, blob_id: int, *, mime: str, kind: str, size: int) -> None: ...
    def set_state(self, blob_id: int, state: str) -> bool: ...
    def runs(self, blob_id: int) -> dict[str, str]: ...
    def claim(self, blob_id: int, stage: str, stale_after: timedelta) -> bool: ...
    def finish(self, blob_id: int, stage: str, outcome: Outcome) -> None: ...
    def postpone(self, blob_id: int, stage: str) -> None: ...
    def skip(self, blob_id: int, stages: Sequence[str]) -> None: ...
    def reset(self, blob_id: int, stages: Sequence[str]) -> None: ...
    def revive(self, blob_id: int, max_attempts: int, limits: Limits) -> None: ...
    def pending_blobs(self, max_attempts: int, limit: int) -> list[int]: ...
    def stale_blobs(self, limits: Limits, limit: int) -> list[int]: ...
    def pages(self, blob_id: int) -> list[PageRow]: ...
    def replace_pages(self, blob_id: int, rows: Sequence[PageRow]) -> None: ...
    def replace_chunks(self, blob_id: int, recipe: int, rows: Sequence[ChunkRow]) -> None: ...
    def pending_chunks(self, blob_id: int, limit: int) -> list[PendingChunk]: ...
    def save_vectors(
        self,
        *,
        model: str,
        revision: str,
        dim: int,
        vectors: Sequence[tuple[int, Sequence[float]]],
    ) -> None: ...
    def attachment_depth(self, blob_id: int, limit: int) -> int: ...
    def link_attachment(self, parent_blob_id: int, found: AttachmentBlob) -> int: ...
    def touch_documents(self, blob_id: int) -> None: ...
    def expire_links(self) -> int: ...
    def prune_audit(self, before: datetime, limit: int) -> int: ...
    def purge_originals(self) -> bool: ...
    def purge_trash(
        self, before: datetime, limit: int, remove_content: Callable[[bytes], None]
    ) -> Purged: ...
    def remove_originals(
        self, contents: Sequence[bytes], remove_original: Callable[[bytes], None]
    ) -> None: ...


class SqlRecords:
    """:class:`Records` over ``repos``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        # The folder and mail scans work on the same pool.
        self.sessions = sessions

    def _do(
        self,
        statement: Callable[Concatenate[Session, Arguments], Answer],
        *args: Arguments.args,
        **kwargs: Arguments.kwargs,
    ) -> Answer:
        with self.sessions.begin() as session:
            return statement(session, *args, **kwargs)

    def blob(self, blob_id: int) -> BlobFacts | None:
        return self._do(blobs.get, blob_id)

    def blob_by_sha256(self, sha256: bytes) -> BlobFacts | None:
        return self._do(blobs.get, sha256)

    def set_content(self, blob_id: int, *, mime: str, kind: str, size: int) -> None:
        self._do(blobs.set_content, blob_id, mime=mime, kind=kind, size=size)

    def set_state(self, blob_id: int, state: str) -> bool:
        return self._do(blobs.set_state, blob_id, state)

    def runs(self, blob_id: int) -> dict[str, str]:
        return {stage: state for stage, state, _ in self._do(processing.runs, blob_id)}

    def claim(self, blob_id: int, stage: str, stale_after: timedelta) -> bool:
        return self._do(processing.claim, blob_id, stage, stale_after)

    def finish(self, blob_id: int, stage: str, outcome: Outcome) -> None:
        self._do(processing.finish, blob_id, stage, outcome)

    def postpone(self, blob_id: int, stage: str) -> None:
        self._do(processing.postpone, blob_id, stage)

    def skip(self, blob_id: int, stages: Sequence[str]) -> None:
        self._do(processing.skip, blob_id, stages)

    def reset(self, blob_id: int, stages: Sequence[str]) -> None:
        self._do(processing.reset, blob_id, stages)

    def revive(self, blob_id: int, max_attempts: int, limits: Limits) -> None:
        self._do(processing.revive, blob_id, max_attempts, limits)

    def pending_blobs(self, max_attempts: int, limit: int) -> list[int]:
        return self._do(blobs.pending, max_attempts, limit)

    def stale_blobs(self, limits: Limits, limit: int) -> list[int]:
        return self._do(processing.stale_blobs, limits, limit)

    def pages(self, blob_id: int) -> list[PageRow]:
        return self._do(blobs.pages, blob_id)

    def replace_pages(self, blob_id: int, rows: Sequence[PageRow]) -> None:
        self._do(blobs.replace_pages, blob_id, rows)

    def replace_chunks(self, blob_id: int, recipe: int, rows: Sequence[ChunkRow]) -> None:
        self._do(chunks.replace, blob_id, recipe, rows)

    def pending_chunks(self, blob_id: int, limit: int) -> list[PendingChunk]:
        return self._do(chunks.pending, blob_id, limit)

    def save_vectors(
        self,
        *,
        model: str,
        revision: str,
        dim: int,
        vectors: Sequence[tuple[int, Sequence[float]]],
    ) -> None:
        self._do(chunks.save_vectors, model=model, revision=revision, dim=dim, vectors=vectors)

    def attachment_depth(self, blob_id: int, limit: int) -> int:
        return self._do(blobs.attachment_depth, blob_id, limit)

    def link_attachment(self, parent_blob_id: int, found: AttachmentBlob) -> int:
        return self._do(blobs.link_attachment, parent_blob_id, found)

    def touch_documents(self, blob_id: int) -> None:
        self._do(blobs.touch_documents, blob_id)

    def expire_links(self) -> int:
        return self._do(links.expire)

    def prune_audit(self, before: datetime, limit: int) -> int:
        return self._do(audit.prune, before, limit)

    def purge_originals(self) -> bool:
        return self._do(household.purge_originals)

    def purge_trash(
        self, before: datetime, limit: int, remove_content: Callable[[bytes], None]
    ) -> Purged:
        return self._do(trash.purge, before, limit, remove_content)

    def remove_originals(
        self, contents: Sequence[bytes], remove_original: Callable[[bytes], None]
    ) -> None:
        # Never committed: the rows that hold the contents meanwhile go when the session closes.
        with self.sessions() as session:
            trash.remove_originals(session, contents, remove_original)
