"""Uploading files."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "uploads",
    (("POST", "/uploads", "upload"),),
)
