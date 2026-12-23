"""The Gotenberg client against the recorded routes."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from openpapers.clients.errors import Permanent, Transient
from openpapers.clients.gotenberg import GotenbergClient
from tests.fakes.gotenberg import PDF, FakeGotenberg


def _client(fake: FakeGotenberg) -> GotenbergClient:
    return GotenbergClient(
        "http://gotenberg.test", password="secret-for-test", transport=fake.transport
    )


def test_an_office_file_goes_to_libreoffice_under_a_name_that_says_its_format(
    tmp_path: Path,
) -> None:
    fake = FakeGotenberg()
    source = tmp_path / "blob"
    source.write_bytes(b"office bytes")
    target = tmp_path / "derived" / "view.pdf"

    _client(fake).office_to_pdf(source, ".docx", target)

    [posted] = fake.posted
    assert posted.path == "/forms/libreoffice/convert"
    assert posted.files == {"document.docx": b"office bytes"}
    # Gotenberg 9 refuses the Gotenberg 8 `pdfa` field.
    assert posted.fields == {"nativePdfa": "PDF/A-2b"}
    assert posted.auth == "openpapers:secret-for-test"
    assert target.read_bytes() == PDF
    assert list(target.parent.iterdir()) == [target]


def test_html_and_markdown_go_to_chromium(tmp_path: Path) -> None:
    fake = FakeGotenberg()
    client = _client(fake)

    client.html_to_pdf(b"<p>hello</p>", tmp_path / "a.pdf")
    client.markdown_to_pdf(b"# Title", tmp_path / "b.pdf")

    html, markdown = fake.posted
    assert (html.path, html.files) == (
        "/forms/chromium/convert/html",
        {"index.html": b"<p>hello</p>"},
    )
    assert markdown.path == "/forms/chromium/convert/markdown"
    assert markdown.files["document.md"] == b"# Title"
    assert b'{{ toHTML "document.md" }}' in markdown.files["index.html"]


@pytest.mark.parametrize(
    ("answer", "error", "code"),
    [
        ("password", Permanent, "gotenberg_refused"),
        ("out_of_memory", Permanent, "gotenberg_refused"),
        ("auth", Permanent, "gotenberg_auth"),
        ("crash", Transient, "gotenberg_unavailable"),
        ("unavailable", Transient, "gotenberg_unavailable"),
    ],
)
def test_an_error_answer_leaves_no_file_and_says_whether_to_try_again(
    tmp_path: Path, answer: str, error: type[Exception], code: str
) -> None:
    target = tmp_path / "view.pdf"

    with pytest.raises(error, match=code):
        _client(FakeGotenberg(answer)).html_to_pdf(b"x", target)

    assert list(tmp_path.iterdir()) == []


def test_a_server_that_cannot_be_reached_is_transient(tmp_path: Path) -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    client = GotenbergClient(
        "http://gotenberg.test", password=None, transport=httpx.MockTransport(refuse)
    )

    with pytest.raises(Transient, match="gotenberg_unavailable"):
        client.html_to_pdf(b"x", tmp_path / "view.pdf")
