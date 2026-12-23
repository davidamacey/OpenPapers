"""``/v1/sources``: the folders and mailboxes documents come from. Admins only."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from .documents import Visibility

SourceKind = Literal["library", "scanner", "mail"]


class Source(BaseModel):
    """One folder or mailbox."""

    id: UUID
    kind: SourceKind
    name: str
    root: str | None
    visibility: Visibility
    enabled: bool
    last_scan_at: datetime | None
    # "ok", "scanning", or the code of what went wrong.
    scan_state: str | None
    waiting: int
    refused: int


class SourceList(BaseModel):
    """Every source."""

    items: list[Source]


class SourceIn(BaseModel):
    """A folder to add. Mailboxes are declared in ``config/mail.yaml``."""

    kind: Literal["library", "scanner"]
    name: str = Field(min_length=1, max_length=100)
    root: str = Field(min_length=1, max_length=1000)
    visibility: Visibility = "private"


class SourceChange(BaseModel):
    """What can be changed; the name ties a source to its declaration."""

    enabled: bool | None = None
    visibility: Visibility | None = None
