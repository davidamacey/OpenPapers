"""Page sizes and page images."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "pages",
    (
        ("GET", "/documents/{document_id}/pages", "list_pages"),
        ("GET", "/documents/{document_id}/pages/{page_no}/image", "get_page_image"),
    ),
)
