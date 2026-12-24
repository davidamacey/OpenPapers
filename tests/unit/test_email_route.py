"""``GET /v1/documents/{id}/email``: headers, the cleaned body and the linked attachments."""

from __future__ import annotations

import hashlib
import sys
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

from openpapers.services import mail_html
from openpapers.services.mail import StoredMail, save_mail

BODY = "<p>Hello</p>"
HEADERS = {
    "from": "Heating <service@example.org>",
    "to": ["a@example.org", "b@example.org"],
    "cc": [],
    "subject": "Visit",
    "date": "2026-01-01T09:00:00+00:00",
    "message_id": "x@example.org",
}


def _mail(harness: Harness, *, analysed: bool = True, body: str | None = BODY) -> UUID:
    """Ann's e-mail with one attachment as its child document."""
    owner, _ = harness.person("ann")
    key, public_id = harness.document(owner, content=b"mail", filename="visit.eml")
    child, _ = harness.document(owner, content=b"attached", filename="invoice.pdf")
    with harness.engine.begin() as connection:
        connection.execute(text("UPDATE blob SET kind = 'email' WHERE id = 1"))
        connection.execute(
            text("UPDATE document SET parent_id = :p WHERE id = :c"), {"p": key, "c": child}
        )
    if analysed:
        sha256 = hashlib.sha256(b"mail").digest()
        path = None
        if body is not None:
            path = f"derived/{sha256.hex()}/mail/body.html"
            (harness.settings.store_dir / path).parent.mkdir(parents=True)
            (harness.settings.store_dir / path).write_text(body)
        stored = StoredMail(headers=HEADERS, body_html_path=path)
        save_mail(harness.settings.store_dir, sha256, 1, stored)
    return public_id


@pytest.fixture
def cleaner(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stands for the sanitiser, which has its own tests."""
    monkeypatch.setattr(mail_html, "clean", lambda body: (f"clean:{body}", "Hello"))


@pytest.mark.usefixtures("cleaner")
def test_an_email_has_headers_a_cleaned_body_and_its_attachments(
    harness: Harness, client: TestClient
) -> None:
    public_id = _mail(harness)

    answer = client.get(f"/v1/documents/{public_id}/email", headers=harness.sign_in(client, "ann"))

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["headers"] == [
        {"label": "From", "value": "Heating <service@example.org>"},
        {"label": "To", "value": "a@example.org, b@example.org"},
        {"label": "Date", "value": "2026-01-01T09:00:00+00:00"},
        {"label": "Subject", "value": "Visit"},
    ]
    assert (body["body_html"], body["body_text"]) == (f"clean:{BODY}", "Hello")
    [attachment] = body["attachments"]
    assert (attachment["filename"], attachment["size_bytes"]) == ("invoice", 8)
    assert attachment["id"] != str(public_id)


@pytest.mark.usefixtures("cleaner")
def test_an_email_outside_ones_access_is_not_there(harness: Harness, client: TestClient) -> None:
    public_id = _mail(harness)
    harness.person("bob")

    answer = client.get(f"/v1/documents/{public_id}/email", headers=harness.sign_in(client, "bob"))

    assert (answer.status_code, answer.json()["code"]) == (404, "not_found")


def test_a_document_that_is_no_email_has_no_email(harness: Harness, client: TestClient) -> None:
    owner, _ = harness.person("ann")
    _, public_id = harness.document(owner)

    answer = client.get(f"/v1/documents/{public_id}/email", headers=harness.sign_in(client, "ann"))

    assert answer.status_code == 404


def test_an_email_not_yet_analysed_is_not_ready(harness: Harness, client: TestClient) -> None:
    public_id = _mail(harness, analysed=False)

    answer = client.get(f"/v1/documents/{public_id}/email", headers=harness.sign_in(client, "ann"))

    assert (answer.status_code, answer.json()["code"]) == (503, "not_ready")


def test_a_body_is_never_sent_uncleaned(
    harness: Harness, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(sys.modules, "nh3", None)  # The library is not installed.
    public_id = _mail(harness)

    answer = client.get(f"/v1/documents/{public_id}/email", headers=harness.sign_in(client, "ann"))

    assert answer.status_code == 503
    assert BODY not in answer.text


@pytest.mark.parametrize(
    ("tag", "name", "value", "kept"),
    [
        ("img", "src", "data:image/png;base64,AAAA", True),
        ("img", "src", "https://tracker.example/pixel.gif", False),
        ("img", "src", "data:text/html,x", False),
        ("a", "href", "https://example.org/", True),
        ("a", "href", " DATA:text/html,x", False),
        ("img", "alt", "data: a chart", True),
    ],
)
def test_only_inline_pictures_load_and_no_link_carries_data(
    tag: str, name: str, value: str, kept: bool
) -> None:
    assert mail_html.attribute(tag, name, value) == (value if kept else None)


def test_the_sanitiser_removes_scripts_and_handlers() -> None:
    pytest.importorskip("nh3")
    dirty = (
        "<script>alert(1)</script><p onclick='x()'>Hi &amp; bye</p>"
        "<img src='data:image/png;base64,AAAA'><img src='https://t.example/p'>"
    )

    html, words = mail_html.clean(dirty)

    assert "script" not in html
    assert "onclick" not in html
    assert "t.example" not in html
    assert "data:image/png;base64,AAAA" in html
    assert words.strip() == "Hi & bye"
