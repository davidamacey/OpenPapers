"""Service tokens."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "service",
    (("GET", "/service/whoami", "whoami"),),
)
