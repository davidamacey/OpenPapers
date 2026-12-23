"""A document's bytes and its e-mail body."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "files",
    (
        ("GET", "/documents/{document_id}/file", "get_file"),
        ("GET", "/documents/{document_id}/email", "get_email"),
    ),
)
