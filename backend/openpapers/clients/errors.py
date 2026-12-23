"""What a call to a program or service raises: transient (retry) or permanent (do not).

``code`` is the short, stable reason stored in ``processing_run.error_code``. No message carries
document text, file names or addresses.
"""

from __future__ import annotations

from http import HTTPStatus

import httpx

_TRANSIENT_STATUS = frozenset({HTTPStatus.REQUEST_TIMEOUT, HTTPStatus.TOO_MANY_REQUESTS})
_AUTH_STATUS = frozenset({HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN})


class StepError(Exception):
    """A processing step could not do its work."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class Transient(StepError):
    """The same call may work later."""


class Busy(StepError):
    """The one slot is taken: try later, with no attempt spent."""


class Waiting(StepError):
    """The graphics card or its service cannot be used now: the stage waits in ``waiting_gpu``."""


class Permanent(StepError):
    """The same call will fail again (bad input, bad credentials, bad set-up)."""


def check_response(response: httpx.Response, service: str) -> None:
    """Raise the typed error of a failed answer. Authentication failures are never retried."""
    status = response.status_code
    if status < HTTPStatus.BAD_REQUEST:
        return
    if status in _AUTH_STATUS:
        raise Permanent(f"{service}_auth")
    if status >= HTTPStatus.INTERNAL_SERVER_ERROR or status in _TRANSIENT_STATUS:
        raise Transient(f"{service}_unavailable")
    raise Permanent(f"{service}_refused")
