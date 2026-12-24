"""The docling-serve client against the recorded async API."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from docling_core.types.doc.document import DoclingDocument

from openpapers.clients.docling import DoclingClient, ResultAlreadyFetched
from openpapers.clients.errors import Permanent, Transient
from tests.fakes.docling import FakeDocling, running


class Clock:
    """Time that passes only when the client sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def _client(fake: FakeDocling, *, timeout_s: float = 900) -> DoclingClient:
    clock = Clock()
    return DoclingClient(
        "http://docling.test",
        timeout_s=timeout_s,
        transport=fake.transport,
        clock=clock,
        sleep=clock.sleep,
    )


def _pdf(tmp_path: Path) -> Path:
    path = tmp_path / "view.pdf"
    path.write_bytes(b"%PDF-1.7")
    return path


def test_a_document_is_submitted_polled_and_fetched(tmp_path: Path) -> None:
    fake = FakeDocling()

    document = _client(fake).convert(_pdf(tmp_path))

    assert DoclingDocument.model_validate(document).texts[0].text.startswith("Synthetic")
    assert [r.url.path.split("/")[2] for r in fake.requests] == [
        "convert",
        "status",
        "status",
        "status",
        "result",
    ]
    form = fake.requests[0].content
    for field, value in (
        ("to_formats", "json"),
        ("do_ocr", "false"),
        ("table_mode", "accurate"),
        ("pipeline", "standard"),
        ("image_export_mode", "placeholder"),
    ):
        assert f'name="{field}"\r\n\r\n{value}\r\n'.encode() in form
    assert fake.requests[1].url.params["wait"] == "5.0"


def test_a_result_fetched_twice_is_refused_without_asking_the_server(tmp_path: Path) -> None:
    fake = FakeDocling(statuses=["success"])
    client = _client(fake)
    task_id = client.submit(_pdf(tmp_path))
    client.wait(task_id)
    client.fetch(task_id)
    asked = len(fake.requests)

    with pytest.raises(ResultAlreadyFetched):
        client.fetch(task_id)

    assert len(fake.requests) == asked


def test_a_fetch_that_broke_is_not_tried_again(tmp_path: Path) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadError("cut", request=request)

    client = DoclingClient(
        "http://docling.test", timeout_s=1, transport=httpx.MockTransport(broken)
    )

    with pytest.raises(Transient):
        client.fetch("task")
    with pytest.raises(ResultAlreadyFetched):
        client.fetch("task")


def test_a_task_that_takes_longer_than_the_limit_is_transient(tmp_path: Path) -> None:
    client = _client(FakeDocling(statuses=["started"]), timeout_s=3)

    with pytest.raises(Transient, match="docling_timeout"):
        client.convert(_pdf(tmp_path))


def test_a_failed_task_is_permanent(tmp_path: Path) -> None:
    with pytest.raises(Permanent, match="docling_failed"):
        _client(FakeDocling(statuses=["failure"])).convert(_pdf(tmp_path))


@pytest.mark.parametrize(
    ("status", "error", "code"),
    [
        (401, Permanent, "docling_auth"),
        (404, Permanent, "docling_refused"),
        (429, Transient, "docling_unavailable"),
        (503, Transient, "docling_unavailable"),
    ],
)
def test_an_error_answer_says_whether_to_try_again(
    tmp_path: Path, status: int, error: type[Exception], code: str
) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(status))
    client = DoclingClient("http://docling.test", timeout_s=1, transport=transport)

    with pytest.raises(error, match=code):
        client.submit(_pdf(tmp_path))


def test_the_fake_serves_the_api_over_a_socket_for_the_browser_tests(tmp_path: Path) -> None:
    with running(FakeDocling(statuses=["success"]), "127.0.0.1", 0) as port:
        client = DoclingClient(f"http://127.0.0.1:{port}", timeout_s=10)
        first, second = client.convert(_pdf(tmp_path)), client.convert(_pdf(tmp_path))

    assert first == second
    assert first["texts"]
