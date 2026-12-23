"""Where documents come from."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "sources",
    (
        ("GET", "/sources", "list_sources"),
        ("POST", "/sources", "add_source"),
        ("PATCH", "/sources/{source_id}", "change_source"),
        ("POST", "/sources/{source_id}/scan", "scan_source"),
    ),
)
