"""Share links: made by who manages a document, opened by guests, ended in every way they can."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

CONTENT = b"%PDF-1.7 synthetic lease"
PAGE = b"synthetic jpeg"
COOKIE = "openpapers_link"


class Lease:
    """Ann's family document with one page and its image; Bob reads it, Kim is a child."""

    def __init__(self, harness: Harness, client: TestClient) -> None:
        self.harness, self.client = harness, client
        self.ann, _ = harness.person("ann")
        self.bob, _ = harness.person("bob")
        self.kim, _ = harness.person("kim", "child", team="kids")
        self.key, self.id = harness.document(
            self.ann, content=CONTENT, visibility="family", pages=1, filename="lease.pdf"
        )
        sha256 = hashlib.sha256(CONTENT).hexdigest()
        image = harness.settings.store_dir / "derived" / sha256 / "r1" / "pages" / "1.jpg"
        image.parent.mkdir(parents=True)
        image.write_bytes(PAGE)
        self.headers = harness.sign_in(client, "ann")

    def create(self, headers: dict[str, str] | None = None, **body: Any) -> Any:
        path = f"/v1/documents/{self.id}/links"
        return self.client.post(path, headers=headers or self.headers, json=body)

    def link(self, **body: Any) -> dict[str, Any]:
        answer = self.create(**body)
        assert answer.status_code == 201, answer.text
        made: dict[str, Any] = answer.json()
        return made

    def open(self, token: str, passphrase: str | None = None, client: str = "guest-a") -> Any:
        return self.client.post(
            f"/v1/public/links/{token}/open",
            json={"passphrase": passphrase},
            headers={"x-forwarded-for": client},
        )

    def guest(self, token: str, tail: str, session: str | None) -> Any:
        headers = {} if session is None else {"cookie": f"{COOKIE}={session}"}
        return self.client.get(f"/v1/public/links/{token}{tail}", headers=headers)

    def opened(self, **body: Any) -> tuple[str, str]:
        token = self.link(**body)["token"]
        answer = self.open(token)
        assert answer.status_code == 200, answer.text
        return token, answer.json()["token"]

    def audited(self) -> list[tuple[str, int | None, str]]:
        rows = self.harness.rows(
            "SELECT action, actor_person_id, detail FROM audit_event ORDER BY id"
        )
        return [tuple(row) for row in rows]

    def change(self, sql: str) -> None:
        with self.harness.engine.begin() as connection:
            connection.execute(text(sql))


@pytest.fixture
def lease(harness: Harness, client: TestClient) -> Lease:
    return Lease(harness, client)


def test_a_link_keeps_only_the_hash_of_its_token_and_ends_in_seven_days(lease: Lease) -> None:
    made = lease.link()

    [(stored, created, expires)] = lease.harness.rows(
        "SELECT token_sha256, created_at, expires_at FROM share_link"
    )
    assert len(made["token"]) >= 43
    assert stored == hashlib.sha256(made["token"].encode()).digest()
    life = datetime.fromisoformat(expires) - datetime.fromisoformat(created)
    assert life == timedelta(days=7)
    assert [(action, actor) for action, actor, _ in lease.audited()] == [("link_create", lease.ann)]
    assert made["token"] not in str(lease.audited())


@pytest.mark.parametrize("days", [0, 91])
def test_a_link_lasts_from_one_to_ninety_days(lease: Lease, days: int) -> None:
    assert lease.create(expires_in_days=days).status_code == 400


def test_the_longest_life_is_exactly_the_setting(lease: Lease) -> None:
    lease.harness.settings.link_max_days = 30

    assert lease.create(expires_in_days=31).status_code == 400
    assert lease.create(expires_in_days=30).status_code == 201


def test_kids_make_no_links_even_to_their_own_documents(lease: Lease) -> None:
    _, own = lease.harness.document(lease.kim, content=b"%PDF drawing")
    headers = lease.harness.sign_in(lease.client, "kim")

    answer = lease.client.post(f"/v1/documents/{own}/links", headers=headers, json={})

    assert answer.status_code == 403, answer.text


def test_only_who_manages_a_document_makes_a_link_to_it(lease: Lease) -> None:
    bob = lease.harness.sign_in(lease.client, "bob")

    assert lease.create(headers=bob).status_code == 403
    assert lease.create(headers=lease.harness.sign_in(lease.client, "kim")).status_code == 404


def test_a_guest_opens_a_link_and_reads_the_pages(lease: Lease) -> None:
    token, session = lease.opened()

    found = lease.guest(token, "/document", session)
    image = lease.guest(token, "/pages/1/image", session)

    assert found.status_code == 200, found.text
    assert found.json()["title"] == "lease"
    assert found.json()["allow_download"] is False
    assert [page["page_no"] for page in found.json()["pages"]["items"]] == [1]
    assert image.content == PAGE
    assert image.headers["cache-control"] == "private, no-cache"
    assert lease.guest(token, "/file", session).status_code == 403
    assert lease.guest(token, "/pages/2/image", session).status_code == 404


def test_a_download_is_given_when_the_link_allows_it_and_is_audited(lease: Lease) -> None:
    token, session = lease.opened(allow_download=True)

    answer = lease.guest(token, "/file", session)

    assert answer.content == CONTENT
    assert answer.headers["content-security-policy"] == "sandbox"
    assert lease.audited()[-1][:2] == ("download", None)


@pytest.mark.parametrize("tail", ["/document", "/file", "/pages/1/image"])
def test_nothing_is_shown_without_this_links_own_session(lease: Lease, tail: str) -> None:
    token, _ = lease.opened(allow_download=True)
    _, other = lease.opened(allow_download=True)

    for session in (None, "made-up", other):
        assert lease.guest(token, tail, session).status_code == 404


@pytest.mark.parametrize(
    "ending",
    [
        "UPDATE share_link SET expires_at = '2020-01-01 00:00:00.000000'",
        "UPDATE share_link SET revoked_at = '2020-01-01 00:00:00.000000'",
        "UPDATE document SET deleted_at = '2020-01-01 00:00:00.000000'",
        "UPDATE person SET disabled_at = '2020-01-01 00:00:00.000000' WHERE subject = 'local:ann'",
        # Whoever made it can no longer read the document.
        "DELETE FROM doc_reader",
    ],
    ids=["expired", "revoked", "trashed", "maker disabled", "maker lost access"],
)
def test_an_ended_link_is_not_there_to_open_or_to_read(lease: Lease, ending: str) -> None:
    token, session = lease.opened()

    lease.change(ending)

    assert lease.open(token).status_code == 404
    assert lease.guest(token, "/document", session).status_code == 404


def test_narrowing_the_visibility_ends_an_open_link(lease: Lease) -> None:
    token, session = lease.opened()

    answer = lease.client.patch(
        f"/v1/documents/{lease.id}", headers=lease.headers, json={"visibility": "private"}
    )

    assert answer.status_code == 200, answer.text
    assert lease.guest(token, "/document", session).status_code == 404


def test_a_link_opens_as_often_as_it_says(lease: Lease) -> None:
    token, session = lease.opened(max_uses=1)

    assert lease.open(token).status_code == 404
    # The guest who opened it goes on reading.
    assert lease.guest(token, "/document", session).status_code == 200


def test_a_passphrase_opens_the_link_and_nothing_else_does(lease: Lease) -> None:
    token = lease.link(passphrase="blue kettle", max_uses=1)["token"]

    for wrong in (None, "red kettle"):
        answer = lease.open(token, wrong)
        assert (answer.status_code, answer.json()["code"]) == (403, "forbidden")

    assert lease.open(token, "blue kettle").status_code == 200
    [(stored,)] = lease.harness.rows("SELECT passphrase_argon2 FROM share_link")
    assert stored.startswith("$argon2id$")


def test_a_client_gets_ten_tries_a_minute(lease: Lease) -> None:
    token = lease.link(passphrase="blue kettle")["token"]

    tries = [lease.open(token, "guess").status_code for _ in range(10)]
    refused = lease.open(token, "blue kettle")

    assert tries == [403] * 10
    assert (refused.status_code, refused.json()["code"]) == (429, "rate_limited")
    assert int(refused.headers["retry-after"]) >= 1
    assert lease.open(token, "blue kettle", client="guest-b").status_code == 200


def test_every_open_is_audited_and_the_token_is_nowhere(
    lease: Lease, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    made = lease.link(passphrase="blue kettle")
    token = made["token"]

    lease.open(token, "guess")
    session = lease.open(token, "blue kettle").json()["token"]
    lease.guest(token, "/document", session)

    opens = [(actor, detail) for action, actor, detail in lease.audited() if action == "link_open"]
    assert [actor for actor, _ in opens] == [None, None]
    assert all(made["id"] in detail for _, detail in opens)
    assert "refused" in opens[0][1]
    assert "refused" not in opens[1][1]
    assert token not in str(lease.audited())
    assert token not in str(lease.harness.redis.values)
    # The test client's own log names the address; the app's loggers must not.
    ours = [r.getMessage() for r in caplog.records if r.name.startswith(("openpapers", "uvicorn"))]
    assert token not in " ".join(ours)


def test_the_links_i_made_are_listed_newest_first_and_revoked_by_me(lease: Lease) -> None:
    first = lease.link()
    second = lease.link(passphrase="blue kettle", allow_download=True, max_uses=3)
    bob = lease.harness.sign_in(lease.client, "bob")

    one = lease.client.get("/v1/links?limit=1", headers=lease.headers).json()
    two = lease.client.get(
        f"/v1/links?limit=1&cursor={one['next_cursor']}", headers=lease.headers
    ).json()

    assert [link["id"] for link in one["items"] + two["items"]] == [second["id"], first["id"]]
    assert two["next_cursor"] is None
    [newest] = one["items"]
    assert UUID(newest["document_id"]) == lease.id
    assert (newest["title"], newest["passphrase"], newest["max_uses"]) == ("lease", True, 3)
    assert (newest["allow_download"], newest["ended"], newest["uses"]) == (True, False, 0)
    assert lease.client.get("/v1/links", headers=bob).json()["items"] == []
    path = f"/v1/links/{first['id']}"
    assert lease.client.delete(path, headers=bob).status_code == 403

    assert lease.client.delete(path, headers=lease.headers).status_code == 204

    listed = lease.client.get("/v1/links", headers=lease.headers).json()["items"]
    assert [link["ended"] for link in listed] == [False, True]
    assert lease.audited()[-1][:2] == ("link_revoke", lease.ann)
    assert lease.open(first["token"]).status_code == 404


def test_a_link_to_a_document_outside_access_cannot_be_revoked(lease: Lease) -> None:
    _, own = lease.harness.document(lease.ann, content=b"%PDF diary")
    made = lease.client.post(f"/v1/documents/{own}/links", headers=lease.headers, json={}).json()
    bob = lease.harness.sign_in(lease.client, "bob")

    assert lease.client.delete(f"/v1/links/{made['id']}", headers=bob).status_code == 404


def test_a_link_is_ended_when_its_uses_or_time_are_spent(lease: Lease) -> None:
    lease.opened(max_uses=1)
    lease.link()
    lease.change("UPDATE share_link SET expires_at = '2020-01-01' WHERE max_uses IS NULL")

    listed = lease.client.get("/v1/links", headers=lease.headers).json()["items"]

    assert [link["ended"] for link in listed] == [True, True]
