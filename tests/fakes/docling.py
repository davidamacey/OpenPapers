"""docling-serve's async API from recorded answers, with its single-use results."""

from __future__ import annotations

import argparse
import itertools
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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
        self._numbers = itertools.count(1)
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, request: httpx.Request) -> httpx.Response:
        """One request, as the server would answer it."""
        request.read()
        self.requests.append(request)
        path = request.url.path
        task = path.rsplit("/", 1)[-1]
        if path == "/v1/convert/file/async":
            submitted = recorded("submit.json")
            # The first task has the recorded id; each one after it has its own.
            number = f"{submitted['task_id'][:-12]}{next(self._numbers):012d}"
            return httpx.Response(200, json={**submitted, "task_id": number})
        if path.startswith("/v1/status/poll/"):
            status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            return httpx.Response(200, json={"task_id": task, "task_status": status})
        if path.startswith("/v1/result/") and task not in self._read:
            self._read.add(task)
            return httpx.Response(200, json=recorded("result.json"))
        return httpx.Response(404, json=recorded("not_found.json"))


def _server(fake: FakeDocling, host: str, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _serve(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            request = httpx.Request(
                self.command,
                f"http://docling{self.path}",
                headers=dict(self.headers),
                content=body,
            )
            answer = fake.answer(request)
            self.send_response(answer.status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer.content)))
            self.end_headers()
            self.wfile.write(answer.content)

        do_GET = do_POST = _serve

    return ThreadingHTTPServer((host, port), Handler)


@contextmanager
def running(fake: FakeDocling, host: str, port: int) -> Iterator[int]:
    """Serve ``fake`` on a thread; the port it listens on (``0`` picks a free one)."""
    with _server(fake, host, port) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_address[1]
        finally:
            server.shutdown()
            thread.join(timeout=5)


def main() -> None:
    """``python -m tests.fakes.docling --host H --port P`` (the browser tests' stack)."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, required=True)
    options = parser.parse_args()
    with _server(FakeDocling(statuses=["success"]), options.host, options.port) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
