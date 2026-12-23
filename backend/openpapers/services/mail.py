"""What the pipeline keeps about an e-mail, for ``GET /v1/documents/{id}/email`` (plan section 11).

``derived/<sha256>/r<recipe>/mail.json`` is written by ``analyze``; the body is the engine's HTML
file that it names. The body is as the sender wrote it: whoever serves it sanitises it. These
functions read files, so a handler calls them off the event loop.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..clients.errors import Permanent
from ..pipeline.paths import StorePaths, write_atomic
from .files import derived_dir

MAX_BODY_BYTES = 20 * 1024 * 1024


class StoredAttachment(BaseModel):
    """One attached file: a blob of its own."""

    sha256: str
    filename: str
    mime: str
    kind: str
    size: int


class StoredMail(BaseModel):
    """``mail.json``."""

    headers: dict[str, Any] = Field(default_factory=dict)
    body_html_path: str | None = None
    attachments: list[StoredAttachment] = Field(default_factory=list)


def mail_file(store: Path, sha256: bytes, recipe: int) -> Path:
    """Where it is kept."""
    return derived_dir(store, sha256, recipe) / "mail.json"


def save_mail(store: Path, sha256: bytes, recipe: int, mail: StoredMail) -> None:
    """Write it, whole or not at all."""
    write_atomic(mail_file(store, sha256, recipe), mail.model_dump_json().encode())


def load_mail(store: Path, sha256: bytes, recipe: int) -> StoredMail | None:
    """What was kept, or None before ``analyze`` has run."""
    path = mail_file(store, sha256, recipe)
    if not path.is_file():
        return None
    return StoredMail.model_validate_json(path.read_bytes())


def body_html(store: Path, mail: StoredMail) -> str | None:
    """The HTML body, or None for a message without one."""
    if mail.body_html_path is None:
        return None
    path = StorePaths(store).inside(mail.body_html_path)
    if path.stat().st_size > MAX_BODY_BYTES:
        raise Permanent("too_big")
    return path.read_text(encoding="utf-8", errors="replace")
