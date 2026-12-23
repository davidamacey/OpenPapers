"""docling-serve's async API from recorded answers, with its single-use results."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

RECORDED = Path(__file__).resolve().parents[1] / "fixtures" / "services" / "docling"


def recorded(name: str) -> Any:
    return json.loads((RECORDED / name).read_text(encoding="utf-8"))


class FakeDocling:
    """``transport`` answers like the server; ``requests`` keeps what was asked."""

    def __init__(self, *, statuses: list[str] | None = None) -> None:
        self.requests: list[httpx.Request] = []
        self.statuses = statuses or [s["task_status"] for s in recorded("status.json")]
        self._read: set[str] = set()
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        path = request.url.path
        task = path.rsplit("/", 1)[-1]
        if path == "/v1/convert/file/async":
            return httpx.Response(200, json=recorded("submit.json"))
        if path.startswith("/v1/status/poll/"):
            status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            return httpx.Response(200, json={"task_id": task, "task_status": status})
        if path.startswith("/v1/result/") and task not in self._read:
            self._read.add(task)
            return httpx.Response(200, json=recorded("result.json"))
        return httpx.Response(404, json=recorded("not_found.json"))
