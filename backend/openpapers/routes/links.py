"""Share links the person made."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "links",
    (
        ("POST", "/documents/{document_id}/links", "create_link"),
        ("GET", "/links", "list_links"),
        ("DELETE", "/links/{link_id}", "revoke_link"),
    ),
)
