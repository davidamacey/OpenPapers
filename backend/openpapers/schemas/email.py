"""``GET /v1/documents/{id}/email``."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel


class Header(BaseModel):
    """One header line, ready to show."""

    label: str
    value: str


class Attachment(BaseModel):
    """An attached file: a document of its own."""

    id: UUID
    filename: str
    mime: str
    size_bytes: int


class Email(BaseModel):
    """An e-mail. ``body_html`` is sanitised; ``body_text`` is the same body without markup."""

    headers: list[Header]
    body_html: str | None
    body_text: str
    attachments: list[Attachment]
