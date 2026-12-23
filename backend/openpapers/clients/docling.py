"""docling-serve 1.43.0, asynchronous API: submit, poll, fetch the result exactly once.

https://github.com/docling-project/docling-serve/blob/v1.43.0/docs/usage.md and
.../docs/configuration.md (``DOCLING_SERVE_SINGLE_USE_RESULTS``: a result can be read once).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from .errors import Permanent, Transient, check_response

# The longest one poll holds the connection open (the server's ``wait`` parameter).
POLL_WAIT_S = 5.0
REQUEST_TIMEOUT_S = 120.0
_SERVICE = "docling"
_OPTIONS = {
    "to_formats": "json",
    "do_ocr": "false",
    "table_mode": "accurate",
    "pipeline": "standard",
    "image_export_mode": "placeholder",
}


class ResultAlreadyFetched(Permanent):
    """A result was asked for twice; the server keeps it for one reading only."""

    def __init__(self) -> None:
        super().__init__("docling_result_fetched")


class DoclingClient:
    """Layout of one document at a time."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_s: float,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_S, transport=transport)
        self._timeout_s = timeout_s
        self._clock = clock
        self._sleep = sleep
        self._fetched: set[str] = set()

    def _request(self, method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        try:
            response = self._http.request(method, url, **kwargs)
        except httpx.TransportError:
            raise Transient("docling_unavailable") from None
        check_response(response, _SERVICE)
        try:
            body = response.json()
        except ValueError:
            raise Permanent("docling_answer") from None
        if not isinstance(body, dict):
            raise Permanent("docling_answer")
        return body

    def submit(self, pdf: Path) -> str:
        """Queue a PDF; the task id of its conversion."""
        with pdf.open("rb") as handle:
            body = self._request(
                "POST",
                "/v1/convert/file/async",
                files={"files": ("document.pdf", handle, "application/pdf")},
                data=_OPTIONS,
            )
        task_id = body.get("task_id")
        if not isinstance(task_id, str) or not task_id.replace("-", "").isalnum():
            raise Permanent("docling_answer")
        return task_id

    def wait(self, task_id: str) -> None:
        """Poll until the task ends, for at most the document's time limit."""
        deadline = self._clock() + self._timeout_s
        while True:
            asked = self._clock()
            status = self._request(
                "GET", f"/v1/status/poll/{task_id}", params={"wait": POLL_WAIT_S}
            ).get("task_status")
            if status == "success":
                return
            if status == "failure":
                raise Permanent("docling_failed")
            if self._clock() >= deadline:
                raise Transient("docling_timeout")
            # A server that answers at once must not be asked in a tight loop.
            if self._clock() - asked < 1.0:
                self._sleep(1.0)

    def fetch(self, task_id: str) -> dict[str, Any]:
        """The DoclingDocument of a finished task. The second call for a task is refused."""
        if task_id in self._fetched:
            raise ResultAlreadyFetched
        # Marked before the request: a broken transfer may already have used the result up.
        self._fetched.add(task_id)
        body = self._request("GET", f"/v1/result/{task_id}")
        document = (body.get("document") or {}).get("json_content")
        if body.get("status") not in ("success", "partial_success") or not document:
            raise Permanent("docling_failed")
        return dict(document)

    def convert(self, pdf: Path) -> dict[str, Any]:
        """Submit, wait and fetch. A retry submits again, so it never re-reads a result."""
        task_id = self.submit(pdf)
        self.wait(task_id)
        return self.fetch(task_id)
