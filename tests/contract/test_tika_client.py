"""The Tika client against the recorded ``/rmeta/text`` answer."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from openpapers.clients.errors import Permanent
from openpapers.clients.tika import TikaClient

RECORDED = Path(__file__).resolve().parents[1] / "fixtures" / "services" / "tika" / "rmeta.json"


def test_the_text_of_every_part_is_joined(tmp_path: Path) -> None:
    requests: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, content=RECORDED.read_bytes())

    source = tmp_path / "blob"
    source.write_bytes(b"bytes")

    text = TikaClient("http://tika.test", transport=httpx.MockTransport(answer)).text(source)

    assert text == "Synthetic text of the file.\n\nSynthetic embedded part."
    assert (requests[0].method, requests[0].url.path) == ("PUT", "/rmeta/text")


def test_an_answer_that_is_not_the_list_is_refused(tmp_path: Path) -> None:
    source = tmp_path / "blob"
    source.write_bytes(b"bytes")
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json={"error": 1}))

    with pytest.raises(Permanent, match="tika_answer"):
        TikaClient("http://tika.test", transport=transport).text(source)
