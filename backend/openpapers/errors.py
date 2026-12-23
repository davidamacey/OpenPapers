"""Errors a service raises and the API answers, without any web framework import.

Provenance: the shape of OpenSuite's backend/opensuite/portal/errors.py (commit b724b6f).
"""

from __future__ import annotations

from typing import Literal

ErrorCode = Literal["not_ready"]


class PapersError(Exception):
    """A refused request: an HTTP status, a stable code and a sentence for a person."""

    def __init__(
        self, status: int, code: ErrorCode, message: str, *, retry_after: int | None = None
    ) -> None:
        super().__init__(status, code, message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after


def not_ready() -> PapersError:
    """The part behind this route is not built yet."""
    return PapersError(503, "not_ready", "This part of OpenPapers is not ready.", retry_after=60)
