"""Sign-in and the signed-in person."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "session",
    (
        ("POST", "/session", "sign_in"),
        ("POST", "/session/gate", "sign_in_from_gate"),
        ("DELETE", "/session", "sign_out"),
        ("GET", "/me", "me"),
    ),
)
