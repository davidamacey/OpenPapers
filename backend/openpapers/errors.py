"""Errors a service raises and the API answers, without any web framework import.

Provenance: the shape of OpenSuite's backend/opensuite/portal/errors.py (commit b724b6f).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

ErrorCode = Literal[
    "not_ready",
    "bad_request",
    "signin_required",
    "signin_failed",
    "rate_limited",
    "not_found",
    "forbidden",
    "too_large",
    "duplicate",
    "busy",
    "on_behalf_of_required",
    "on_behalf_of_invalid",
    "on_behalf_of_not_allowed",
    "on_behalf_of_read_only",
]


class PapersError(Exception):
    """A refused request: an HTTP status, a stable code and a sentence for a person.

    ``extra`` holds more fields of the answer's body (a duplicate upload names the document).
    """

    def __init__(
        self,
        status: int,
        code: ErrorCode,
        message: str,
        *,
        retry_after: int | None = None,
        extra: Mapping[str, object] | None = None,
    ) -> None:
        super().__init__(status, code, message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.extra = dict(extra or {})


def not_ready() -> PapersError:
    """The part behind this route is not built or not set up yet."""
    return PapersError(503, "not_ready", "This part of OpenPapers is not ready.", retry_after=60)


def signin_required() -> PapersError:
    """No live session or token: every way of not being signed in answers the same."""
    return PapersError(401, "signin_required", "Please sign in.")


def rate_limited(wait_s: int) -> PapersError:
    """Too many requests; try again after ``wait_s`` seconds."""
    return PapersError(429, "rate_limited", "Too many tries. Wait a moment.", retry_after=wait_s)


def not_found() -> PapersError:
    """No such thing, or not this person's to see: the two answer the same."""
    return PapersError(404, "not_found", "That is not here.")


def forbidden() -> PapersError:
    """The person may read it but may not do this."""
    return PapersError(403, "forbidden", "You may not do that.")


def bad_request(message: str = "The request is not valid.") -> PapersError:
    """The request cannot be used; the message never quotes the input."""
    return PapersError(400, "bad_request", message)


def busy() -> PapersError:
    """A bounded resource is full."""
    return PapersError(503, "busy", "OpenPapers is busy. Try again shortly.", retry_after=5)
