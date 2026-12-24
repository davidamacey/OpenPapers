"""Share links, and what a guest sees behind one."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr

from .documents import PageList


class LinkIn(BaseModel):
    """A new link. It always ends."""

    expires_in_days: int = Field(default=7, ge=1, le=90)
    passphrase: SecretStr | None = Field(default=None, min_length=1, max_length=256)
    allow_download: bool = False
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)


class LinkCreated(BaseModel):
    """A new link. The token is in this answer only: the server keeps its hash."""

    id: UUID
    token: str
    expires_at: datetime


class Link(BaseModel):
    """One link as its maker sees it."""

    id: UUID
    document_id: UUID
    title: str
    created_at: datetime
    expires_at: datetime
    uses: int
    max_uses: int | None
    allow_download: bool
    passphrase: bool
    # Revoked, expired or used as often as it may be.
    ended: bool


class LinkList(BaseModel):
    """The links a person made, newest first."""

    items: list[Link]
    next_cursor: str | None


class LinkOpenIn(BaseModel):
    """What a guest types to open a link."""

    passphrase: SecretStr | None = Field(default=None, max_length=256)


class LinkSession(BaseModel):
    """What the web keeps in the guest's cookie."""

    token: str
    expires_at: datetime


class GuestDocument(BaseModel):
    """The document behind a link."""

    title: str
    allow_download: bool
    pages: PageList
