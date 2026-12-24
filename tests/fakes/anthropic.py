"""A Messages API that streams a cited answer and keeps every request it was sent.

Point the SDK at it with its base URL (``ANTHROPIC_BASE_URL`` for a running API). Without a
script it answers with the text block that shares the most words with the question, and cites it.
``GET /__requests`` lists what was received, ``DELETE /__requests`` forgets it.

Run alone: ``python -m tests.fakes.anthropic --port 8090``.

Provenance: the event and citation shapes are those of
https://platform.claude.com/docs/en/build-with-claude/streaming and
https://platform.claude.com/docs/en/build-with-claude/search-results (read 2026-12-23).
"""

from __future__ import annotations

import argparse
import json
import re
import threading
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass(frozen=True)
class Cite:
    """Blocks ``[start, end)`` of the search result at ``index``."""

    index: int
    start: int
    end: int


@dataclass(frozen=True)
class Say:
    """One text block of the answer."""

    text: str
    cites: tuple[Cite, ...] = ()


@dataclass
class Script:
    """How the next requests are answered."""

    answer: Sequence[Say] | None = None
    status: int = 200
    stop_reason: str = "end_turn"
    requests: list[dict[str, Any]] = field(default_factory=list)


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def _results(request: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        block
        for message in request.get("messages", ())
        if isinstance(message.get("content"), list)
        for block in message["content"]
        if block.get("type") == "search_result"
    ]


def best_answer(request: dict[str, Any]) -> list[Say]:
    """The block that shares the most words with the question, quoted and cited."""
    question = _words(
        " ".join(
            block["text"]
            for message in request.get("messages", ())
            for block in message["content"]
            if block.get("type") == "text"
        )
    )
    blocks = [
        (len(question & _words(block["text"])), -index, -number, block["text"])
        for index, result in enumerate(_results(request))
        for number, block in enumerate(result["content"])
    ]
    if not blocks:
        return [Say("The results do not say.")]
    _, index, number, text = max(blocks)
    return [Say(text, (Cite(-index, -number, -number + 1),))]


def _events(request: dict[str, Any], script: Script) -> Iterator[dict[str, Any]]:
    results = _results(request)
    yield {
        "type": "message_start",
        "message": {
            "id": "msg_fake",
            "type": "message",
            "role": "assistant",
            "content": [],
            "model": request.get("model"),
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    }
    answer = script.answer if script.answer is not None else best_answer(request)
    for position, said in enumerate(answer):
        start: dict[str, Any] = {"type": "text", "text": ""}
        if said.cites:
            start["citations"] = []
        yield {"type": "content_block_start", "index": position, "content_block": start}
        for cite in said.cites:
            # A script may cite what was not offered; the source and title are then made up.
            result = results[cite.index] if 0 <= cite.index < len(results) else {}
            quoted = result.get("content", [])[cite.start : cite.end]
            citation = {
                "type": "search_result_location",
                "cited_text": "".join(block["text"] for block in quoted),
                "source": result.get("source", "/d/unknown"),
                "title": result.get("title"),
                "search_result_index": cite.index,
                "start_block_index": cite.start,
                "end_block_index": cite.end,
            }
            delta = {"type": "citations_delta", "citation": citation}
            yield {"type": "content_block_delta", "index": position, "delta": delta}
        delta = {"type": "text_delta", "text": said.text}
        yield {"type": "content_block_delta", "index": position, "delta": delta}
        yield {"type": "content_block_stop", "index": position}
    yield {
        "type": "message_delta",
        "delta": {"stop_reason": script.stop_reason, "stop_sequence": None},
        "usage": {"output_tokens": 1},
    }
    yield {"type": "message_stop"}


class _Handler(BaseHTTPRequestHandler):
    script: Script

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("content-type", content_type)
        self.send_header("content-length", str(len(body)))
        # The SDK would otherwise retry an error after a pause.
        self.send_header("x-should-retry", "false")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._send(200, "application/json", json.dumps(self.script.requests).encode())

    def do_DELETE(self) -> None:
        self.script.requests.clear()
        self._send(200, "application/json", b"[]")

    def do_POST(self) -> None:
        request = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.script.requests.append(request)
        if self.script.status != 200:
            error = {"type": "error", "error": {"type": "api_error", "message": "fake"}}
            self._send(self.script.status, "application/json", json.dumps(error).encode())
            return
        body = "".join(
            f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
            for event in _events(request, self.script)
        )
        self._send(200, "text/event-stream", body.encode())

    def log_message(self, format: str, *args: Any) -> None:
        """Quiet: the requests hold document text."""


class FakeAnthropic:
    """The server on a thread of its own; use it as a context manager."""

    def __init__(self, *, host: str = "127.0.0.1", port: int = 0) -> None:
        self.script = Script()
        handler = type("Handler", (_Handler,), {"script": self.script})
        self.server = ThreadingHTTPServer((host, port), handler)

    @property
    def url(self) -> str:
        """The base URL the SDK is given."""
        host, port = self.server.server_address[:2]
        return f"http://{host!s}:{port}"

    def __enter__(self) -> FakeAnthropic:
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self.server.shutdown()
        self.server.server_close()


def main() -> None:
    """Serve until stopped."""
    parser = argparse.ArgumentParser(description="A fake Messages API.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    given = parser.parse_args()
    FakeAnthropic(host=given.host, port=given.port).server.serve_forever()


if __name__ == "__main__":
    main()
