"""An e-mail's attachments follow the e-mail: who may read them, and who gets their own."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

from openpapers.queue import STORE_TASK


@pytest.mark.parametrize(("kind", "queued"), [("email", 1), ("pdf", 0)])
def test_a_second_owner_of_a_ready_email_gets_the_attachments_made(
    harness: Harness, client: TestClient, kind: str, queued: int
) -> None:
    ann, _ = harness.person("ann")
    harness.person("bob")
    harness.document(ann, content=b"Subject: visit", filename="visit.eml")
    with harness.engine.begin() as connection:
        connection.execute(text("UPDATE blob SET kind = :k"), {"k": kind})

    answer = client.post(
        "/v1/uploads",
        headers=harness.sign_in(client, "bob"),
        files={"file": ("visit.eml", b"Subject: visit")},
    )

    assert answer.status_code == 202, answer.text
    assert [name for name, _, _ in harness.queue.sent] == [STORE_TASK] * queued
    # The worker takes the staged copy; without a task nothing would remove it.
    assert len(list((harness.settings.store_dir / "staging").iterdir())) == queued


class Mail:
    """Ann's e-mail, its attachment, and the attachment of an e-mail attached to it."""

    def __init__(self, harness: Harness, client: TestClient) -> None:
        self.harness, self.client = harness, client
        self.ann, _ = harness.person("ann")
        self.bob, self.bob_id = harness.person("bob", team=None)
        self.keys: list[int] = []
        self.ids: list[UUID] = []
        for n, name in enumerate(("mail.eml", "attached.eml", "invoice.pdf")):
            key, public_id = harness.document(self.ann, content=bytes([n]), filename=name)
            self.keys.append(key)
            self.ids.append(public_id)
        with harness.engine.begin() as connection:
            for child, parent in ((1, 0), (2, 1)):
                connection.execute(
                    text("UPDATE document SET parent_id = :p WHERE id = :c"),
                    {"p": self.keys[parent], "c": self.keys[child]},
                )
        self.headers = harness.sign_in(client, "ann")

    def send(self, method: str, path: str = "", n: int = 0, **options: Any) -> None:
        answer = self.client.request(
            method, f"/v1/documents/{self.ids[n]}{path}", headers=self.headers, **options
        )
        assert answer.status_code < 300, answer.text

    def readers(self, person: int) -> list[int]:
        rows = self.harness.rows(
            "SELECT document_id FROM doc_reader WHERE person_id = :p ORDER BY 1", p=person
        )
        return [row[0] for row in rows]


@pytest.fixture
def mail(harness: Harness, client: TestClient) -> Mail:
    return Mail(harness, client)


def test_a_share_of_an_email_reaches_its_attachments_and_leaves_with_it(mail: Mail) -> None:
    mail.send("POST", "/shares", json={"person_id": str(mail.bob_id), "permission": "view"})

    assert mail.readers(mail.bob) == mail.keys

    mail.send("DELETE", f"/shares?person_id={mail.bob_id}")

    assert mail.readers(mail.bob) == []


def test_an_attachments_own_share_outlives_the_emails(mail: Mail) -> None:
    share = {"person_id": str(mail.bob_id), "permission": "view"}
    mail.send("POST", "/shares", n=2, json=share)
    mail.send("POST", "/shares", json=share)

    mail.send("DELETE", f"/shares?person_id={mail.bob_id}")

    assert mail.readers(mail.bob) == mail.keys[2:]


def test_visibility_and_the_sensitive_mark_of_an_email_reach_its_attachments(mail: Mail) -> None:
    cat, _ = mail.harness.person("cat")
    mail.send("PATCH", json={"visibility": "family", "sensitive": True})

    assert mail.readers(cat) == mail.keys
    rows = mail.harness.rows("SELECT visibility, sensitive, revision FROM document ORDER BY id")
    assert [(v, bool(s)) for v, s, _ in rows] == [("family", True)] * 3
    assert len({r for _, _, r in rows}) == 1

    with mail.harness.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO share_link (public_id, document_id, token_sha256, expires_at, "
                "created_by) VALUES (x'01', :d, x'02', '2999-01-01', :o)"
            ),
            {"d": mail.keys[2], "o": mail.ann},
        )
    mail.send("PATCH", json={"visibility": "private"})

    assert mail.readers(cat) == []
    assert mail.harness.rows("SELECT id FROM share_link WHERE revoked_at IS NULL") == []


def test_a_change_of_an_attachment_leaves_the_email_alone(mail: Mail) -> None:
    mail.send("PATCH", n=2, json={"visibility": "family"})

    rows = mail.harness.rows("SELECT visibility FROM document ORDER BY id")
    assert [row[0] for row in rows] == ["private", "private", "family"]
