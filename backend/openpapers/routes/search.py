"""Search over what the person may read."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "search",
    (("GET", "/search", "search"),),
)
