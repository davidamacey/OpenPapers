"""OpenProcessor's ``POST /ocr/predict`` in memory.

Provenance: the shape is read from OpenProcessor's code at commit b13e967287
(``src/routers/ocr.py``: ``OcrPredictResponse``, ``TextRegion``, the query parameters and their
defaults; ``src/services/engine_inference.py``: the score filter, at most 128 lines per image, quad
corners clockwise from the top left; ``src/services/accounts/credentials.py``: the bearer key).

It "reads" test pictures: every run of dark rows is one line, and the width of the run names it
(``300 + 4 * number`` pixels, so keep test pictures at most 1920 pixels wide).
"""

from __future__ import annotations

import io
import json
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
from PIL import Image, ImageDraw

MAX_LINES = 128
BAR_LEFT = 50
BAR_BASE = 300
BAR_STEP = 4


def page(width: int, height: int, lines: Mapping[int, tuple[int, int]]) -> Image.Image:
    """A white page with one black bar per line: ``{number: (top, bar height)}``."""
    image = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(image)
    for number, (top, tall) in lines.items():
        right = BAR_LEFT + BAR_BASE + BAR_STEP * number
        draw.rectangle((BAR_LEFT, top, right - 1, top + tall - 1), fill=0)
    return image


def text_of(number: int) -> str:
    return f"line {number:03d}"


def _found(image: Image.Image) -> list[tuple[int, int, int, int]]:
    dark = image.convert("L").point(lambda v: 255 if v < 128 else 0)
    width, height = dark.size
    boxes: list[tuple[int, int, int, int]] = []
    run: tuple[int, int, int] | None = None  # left, top, right
    for y in range(height + 1):
        row = dark.crop((0, y, width, y + 1)).getbbox() if y < height else None
        if row is None:
            if run:
                boxes.append((run[0], run[1], run[2], y))
            run = None
        elif run is None:
            run = (row[0], y, row[2])
        else:
            run = (min(run[0], row[0]), run[1], max(run[2], row[2]))
    return boxes


def _upload(request: httpx.Request) -> Image.Image:
    head = f"Content-Type: {request.headers['content-type']}\r\n\r\n".encode()
    message = BytesParser(policy=HTTP).parsebytes(head + request.content)
    [part] = [p for p in message.iter_parts() if p.get_filename()]
    assert 'name="image"' in str(part["Content-Disposition"])
    sent = part.get_payload(decode=True)
    assert isinstance(sent, bytes)
    return Image.open(io.BytesIO(sent))


class FakeOpenProcessor:
    """``transport`` answers like the route; ``requests`` and ``sizes`` keep what was asked."""

    def __init__(
        self,
        *,
        key: str = "test-key",
        status: int = 200,
        rec_scores: Mapping[int, float] | None = None,
    ) -> None:
        self.key = key
        self.status = status
        self.rec_scores = dict(rec_scores or {})
        self.requests: list[httpx.Request] = []
        self.sizes: list[tuple[int, int]] = []
        self.transport = httpx.MockTransport(self.answer)

    def answer(self, request: httpx.Request) -> httpx.Response:
        request.read()
        self.requests.append(request)
        if request.headers.get("authorization") != f"Bearer {self.key}":
            return httpx.Response(401, json={"detail": "not signed in"})
        if request.url.path != "/ocr/predict":
            return httpx.Response(404, json={"detail": "not found"})
        if self.status != 200:
            return httpx.Response(self.status, json={"detail": "unavailable"})
        image = _upload(request)
        self.sizes.append(image.size)
        asked = request.url.params
        regions = []
        for left, top, right, bottom in _found(image)[:MAX_LINES]:
            number = round((right - left - BAR_BASE) / BAR_STEP)
            rec = self.rec_scores.get(number, 0.99)
            if rec < float(asked.get("min_rec_score", "0.8")):
                continue
            if float(asked.get("min_det_score", "0.5")) > 0.9:
                continue
            regions.append(
                {
                    "text": text_of(number),
                    "box": [left, top, right, top, right, bottom, left, bottom],
                    "box_normalized": [
                        left / image.width,
                        top / image.height,
                        right / image.width,
                        bottom / image.height,
                    ],
                    "det_score": 0.9,
                    "rec_score": rec,
                    "rec_error": None,
                }
            )
        texts = [r["text"] for r in regions]
        body = {
            "status": "success",
            "texts": texts,
            "regions": regions,
            "full_text": " ".join(str(t) for t in texts),
            "num_texts": len(regions),
            "image": {"width": image.width, "height": image.height},
            "total_time_ms": 1.0,
        }
        return httpx.Response(200, content=json.dumps(body))


@contextmanager
def running(fake: FakeOpenProcessor) -> Iterator[str]:
    """Serve ``fake`` on the loopback for a program of its own; its address."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            request = httpx.Request(
                "POST", f"http://fake{self.path}", headers=dict(self.headers), content=body
            )
            answer = fake.answer(request)
            self.send_response(answer.status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer.content)))
            self.end_headers()
            self.wfile.write(answer.content)

        def log_message(self, format: str, *args: object) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_address[1]}"
        finally:
            server.shutdown()
            thread.join(timeout=5)
