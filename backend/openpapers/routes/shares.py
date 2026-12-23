"""Who else may read a document."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "shares",
    (
        ("GET", "/documents/{document_id}/shares", "list_shares"),
        ("POST", "/documents/{document_id}/shares", "add_share"),
        ("DELETE", "/documents/{document_id}/shares", "remove_share"),
    ),
)
