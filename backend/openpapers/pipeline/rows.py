"""The values that pass between the stages and the repositories. No behaviour."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class BlobFacts:
    """What the pipeline needs to know about a blob."""

    id: int
    sha256: bytes
    kind: str
    mime: str
    recipe: int
    state: str
    page_count: int | None = None

    @property
    def hex(self) -> str:
        return self.sha256.hex()


@dataclass(frozen=True)
class Outcome:
    """How a run of a stage ended. ``attempts`` sets the count (None leaves it)."""

    state: str
    error_code: str | None = None
    attempts: int | None = None


DONE = Outcome("done")


@dataclass(frozen=True)
class PageRow:
    """One row of ``page``."""

    page_no: int
    width_pt: float
    height_pt: float
    rotation: int
    text_source: str
    ocr_state: str
    phash: int | None = None


@dataclass(frozen=True)
class ChunkRow:
    """One row of ``chunk``. ``elements``: ``[{text, page, box}]``, top-left origin, 0 to 1."""

    ordinal: int
    kind: str
    heading: str
    page_from: int
    page_to: int
    elements: Sequence[dict[str, Any]]
    text: str
    token_count: int


@dataclass(frozen=True)
class PendingChunk:
    """A chunk that has no vector yet."""

    id: int
    heading: str
    text: str


@dataclass(frozen=True)
class AttachmentBlob:
    """An e-mail attachment that is already in the content store."""

    sha256: bytes
    size_bytes: int
    mime: str
    kind: str
    filename: str


@dataclass(frozen=True)
class Purged:
    """What one batch of the trash's purge removed: how many documents, and the contents that
    nothing uses any more."""

    documents: int
    contents: Sequence[bytes]
