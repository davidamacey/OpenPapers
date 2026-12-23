"""The feed the portal reads (plan section 16) and who-am-I (``service-access.md`` section 4.4).

``contracts/suite-feed.schema.json`` is generated from these: OpenSuite's contract test reads it.
"""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from .search import Box

TrackKind = Literal["text", "table", "ocr", "email"]


class FeedQuery(BaseModel):
    """Which changes, and which page of them."""

    updated_since: AwareDatetime | None = None
    cursor: str | None = Field(default=None, max_length=1000)
    limit: int = Field(default=100, ge=1, le=200)


class DeletedQuery(BaseModel):
    """Which removals, and which page of them."""

    since: AwareDatetime | None = None
    cursor: str | None = Field(default=None, max_length=1000)
    limit: int = Field(default=100, ge=1, le=200)


class FeedRef(BaseModel):
    """A document that is in the feed; ``fingerprint`` changes when it does."""

    external_id: UUID
    kind: Literal["document"]
    fingerprint: str
    updated_at: AwareDatetime


class FeedPage(BaseModel):
    """Documents, oldest change first."""

    items: list[FeedRef]
    next_cursor: str | None


class FeedItem(BaseModel):
    """One passage, with where it is on its first page."""

    text: str
    # The headings above it.
    label: str | None
    page: int
    # Left, top, right, bottom of the region, top-left origin, each 0 to 1 of the page.
    region: Box
    origin: Literal["model"]


class FeedTrack(BaseModel):
    """The passages of one kind."""

    kind: TrackKind
    # The processing that made them: ``docling-r<recipe>`` or ``engine-r<recipe>``.
    model: str
    items: list[FeedItem]


class FeedLink(BaseModel):
    """Where the document opens in the app: ``?page=<n>&region=<x0,y0,x1,y1>`` shows a passage."""

    page_path: str


class FeedAsset(BaseModel):
    """One document with its passages."""

    external_id: UUID
    kind: Literal["document"]
    title: str
    # The document's own date, at noon UTC so that no time zone moves it to another day.
    captured_at: AwareDatetime | None
    link: FeedLink
    content_sha256: str
    tracks: list[FeedTrack]


class DeletedRef(BaseModel):
    """A document to forget: deleted, trashed, marked sensitive or no longer the household's."""

    external_id: UUID
    updated_at: AwareDatetime


class DeletedPage(BaseModel):
    """Removals, oldest change first."""

    items: list[DeletedRef]
    next_cursor: str | None


class PrincipalRef(BaseModel):
    """The program."""

    id: UUID
    name: str


class GrantedPerson(BaseModel):
    """A person the program may act for."""

    id: UUID
    display_name: str


class Whoami(BaseModel):
    """What a token is and may do."""

    principal: PrincipalRef
    scopes: list[str]
    expires_at: AwareDatetime
    people: list[GrantedPerson]
