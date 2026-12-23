"""The guest view behind a share link."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "public",
    (
        ("POST", "/public/links/{token}/open", "open_link"),
        ("GET", "/public/links/{token}/document", "get_linked_document"),
        ("GET", "/public/links/{token}/file", "get_linked_file"),
        ("GET", "/public/links/{token}/pages/{page_no}/image", "get_linked_page_image"),
    ),
)
