"""Questions answered from the person's documents."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "ask",
    (("POST", "/ask", "ask"),),
)
