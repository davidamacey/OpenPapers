"""Documents, their versions, pages and processing."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from .common import ErrorBody, PersonRef

Visibility = Literal["private", "family", "household"]
BlobKind = Literal["pdf", "image", "office", "email", "text", "other"]
BlobState = Literal["new", "processing", "ready", "failed"]
Scope = Literal["mine", "shared", "family", "all"]
# The library also lists the trash; search does not.
LibraryScope = Literal[Scope, "trash"]
Sort = Literal["added", "date"]
TextSource = Literal["pdf", "ocr", "none"]
OcrState = Literal["not_needed", "pending", "done", "failed"]
Stage = Literal["store", "analyze", "convert", "ocr", "layout", "chunk", "embed", "classify"]
StageState = Literal["queued", "running", "done", "failed", "skipped", "waiting_gpu"]


class DocumentCard(BaseModel):
    """One document in the library."""

    id: UUID
    title: str
    kind: BlobKind
    state: BlobState
    page_count: int | None
    visibility: Visibility
    doc_date: date | None
    added_at: datetime
    owner: PersonRef
    mine: bool


class LibraryQuery(BaseModel):
    """Which documents, in which order, and which page."""

    cursor: str | None = None
    limit: int | None = Field(default=None, ge=1, le=100)
    scope: LibraryScope = "all"
    sort: Sort = "added"
    tag: str | None = Field(default=None, max_length=100)
    kind: BlobKind | None = None
    date_from: date | None = Field(default=None, alias="from")
    date_to: date | None = Field(default=None, alias="to")


class DocumentList(BaseModel):
    """A page of the library."""

    items: list[DocumentCard]
    next_cursor: str | None


class Document(DocumentCard):
    """One document with everything its page shows."""

    mime: str
    size_bytes: int
    filename: str
    updated_at: datetime
    revision: int
    sensitive: bool
    can_edit: bool
    can_manage: bool
    has_sheet: bool
    """A spreadsheet: ``GET .../sheet`` has its cells once it is processed."""


class PageTextQuery(BaseModel):
    """Which pages' words: ``last`` is ``first`` when it is not given."""

    first: int = Field(default=1, ge=1, le=1_000_000)
    last: int | None = Field(default=None, ge=1, le=1_000_000)


class PageTextItem(BaseModel):
    """The words of one page, in reading order."""

    page_no: int
    text: str


class PageText(BaseModel):
    """The words of a few pages; a page without any has no item."""

    items: list[PageTextItem]


class DocumentChange(BaseModel):
    """What may be changed; a field left out stays. ``doc_date: null`` removes the date."""

    title: str | None = Field(default=None, min_length=1, max_length=500)
    doc_date: date | None = None
    visibility: Visibility | None = None
    sensitive: bool | None = None


class UploadResult(BaseModel):
    """An accepted file and how far its processing is."""

    document: Document
    state: BlobState


class DuplicateBody(ErrorBody):
    """This person already holds these bytes; ``keep_both`` uploads them again."""

    document: Document | None = None


class Version(BaseModel):
    """One content the document has held."""

    id: UUID
    version_no: int
    filename: str
    created_at: datetime
    size_bytes: int
    kind: BlobKind
    current: bool


class VersionList(BaseModel):
    """Versions, newest first."""

    items: list[Version]
    next_cursor: str | None


AuditAction = Literal[
    "view",
    "download",
    "share",
    "unshare",
    "link_create",
    "link_open",
    "link_revoke",
    "delete",
    "restore",
    "ask_cited",
]


class Activity(BaseModel):
    """One thing that was done to the document."""

    at: datetime
    action: AuditAction
    # No actor: a guest with a link, or an account that is gone.
    actor: PersonRef | None
    via_link: bool
    # A link that was tried with a wrong passphrase.
    refused: bool
    # What a share or unshare by visibility set.
    visibility: Visibility | None


class ActivityList(BaseModel):
    """What was done to the document, newest first."""

    items: list[Activity]
    next_cursor: str | None


class PageInfo(BaseModel):
    """One page's size and text."""

    page_no: int
    width_pt: float
    height_pt: float
    rotation: int
    text_source: TextSource
    ocr_state: OcrState


class PageList(BaseModel):
    """Pages in order."""

    items: list[PageInfo]
    next_cursor: str | None


class StageInfo(BaseModel):
    """One stage of the processing."""

    stage: Stage
    state: StageState
    error_code: str | None


class DocumentEvent(BaseModel):
    """The data of one server-sent ``state`` event."""

    state: BlobState
    stages: list[StageInfo]
