"""Service tokens: the answers of ``service-access.md`` section 4.3, row by row, and section 8."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from search_fakes import FakeRepo, candidate
from service_setup import (
    FEED,
    HEARTH,
    ON_BEHALF,
    bearer,
    disable,
    principal,
    token,
    token_text,
)
from sqlalchemy import event, insert, text, update

from openpapers.db.models import Document, DocumentTag, ServiceGrant, Tag
from openpapers.routes.search import search_repo


class Household:
    """Ann and Bob with one private document each, and Hearth granted for Ann and Bob."""

    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.ann_key, self.ann = harness.person("ann")
        self.bob_key, self.bob = harness.person("bob")
        self.carl_key, self.carl = harness.person("carl")
        self.ann_doc_key, self.ann_doc = harness.document(self.ann_key, content=b"ann", pages=1)
        self.bob_doc_key, self.bob_doc = harness.document(self.bob_key, content=b"bob")
        self.hearth = principal(harness, "hearth", [self.ann_key, self.bob_key])
        self.token = token(harness, self.hearth, "hearth")

    def as_(self, person: uuid.UUID) -> dict[str, str]:
        return bearer(self.token, person)


@pytest.fixture
def home(harness: Harness) -> Household:
    return Household(harness)


def refused(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["code"]


def path(document: uuid.UUID) -> str:
    return f"/v1/documents/{document}"


# Row: the person's own item, with token, scope and grant (A1); another person's (A2, 404).


def test_a_program_reads_as_the_person_it_names(home: Household, client: TestClient) -> None:
    own = client.get(path(home.ann_doc), headers=home.as_(home.ann))
    others = client.get(path(home.bob_doc), headers=home.as_(home.ann))

    assert (own.status_code, own.json().get("mine")) == (200, True)
    assert refused(others) == (404, "not_found")


def test_the_list_and_the_bytes_follow_the_person(home: Household, client: TestClient) -> None:
    listed = client.get("/v1/documents", headers=home.as_(home.bob))
    own = client.get(path(home.ann_doc) + "/file", headers=home.as_(home.ann))
    others = client.get(path(home.ann_doc) + "/file", headers=home.as_(home.bob))

    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [str(home.bob_doc)]
    assert (own.status_code, own.content) == (200, b"ann")
    assert others.status_code == 404


# Row: unknown, malformed or wrong secret -> 401, one answer.


def test_every_bad_token_answers_the_same_401(
    harness: Harness, home: Household, client: TestClient
) -> None:
    bad = {
        "unknown": token_text("nobody"),
        "malformed": "opst_short",
        "expired": token(harness, home.hearth, "old", expires_at=datetime.now(UTC)),
        "revoked": token(harness, home.hearth, "gone", revoked_at=datetime.now(UTC)),
    }
    answers = {
        name: client.get("/v1/documents", headers=bearer(value, home.ann))
        for name, value in bad.items()
    }

    assert {a.status_code for a in answers.values()} == {401}
    assert {a.text for a in answers.values()} == {answers["unknown"].text}
    assert answers["unknown"].json()["code"] == "signin_required"


# Row: route closed to service tokens, or scope missing -> 403.


def test_a_token_without_the_scope_is_refused(
    harness: Harness, home: Household, client: TestClient
) -> None:
    feed_only = token(harness, home.hearth, "feed", FEED)

    answer = client.get("/v1/documents", headers=bearer(feed_only, home.ann))

    assert refused(answer) == (403, "forbidden")


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("PATCH", "", {"title": "mine now"}),
        ("DELETE", "", None),
        ("POST", "/reprocess", None),
        ("POST", "/shares", {"team": "family"}),
        ("GET", "/shares", None),
    ],
)
def test_a_program_writes_nothing(
    home: Household, client: TestClient, method: str, suffix: str, body: object
) -> None:
    sql = "SELECT title, visibility, deleted_at, revision FROM document"
    before = home.harness.rows(sql)

    answer = client.request(
        method, path(home.ann_doc) + suffix, headers=home.as_(home.ann), json=body
    )

    assert refused(answer) == (403, "forbidden")
    assert home.harness.rows(sql) == before
    assert home.harness.queue.sent == []


# A9 and A10: every route of the contract that is not listed here refuses a service token.

OPEN_TO_PROGRAMS = {
    ("get", "/v1/documents"),
    ("get", "/v1/documents/{document_id}"),
    ("get", "/v1/documents/{document_id}/file"),
    ("get", "/v1/documents/{document_id}/pages"),
    ("get", "/v1/documents/{document_id}/pages/{page_no}/image"),
    ("get", "/v1/documents/{document_id}/text"),
    ("get", "/v1/search"),
    ("post", "/v1/ask"),
    ("get", "/v1/service/whoami"),
}
# No credential is read at all.
PUBLIC = {
    ("get", "/healthz"),
    ("get", "/readyz"),
    ("post", "/v1/session"),
    ("post", "/v1/session/gate"),
    # A guest's share link: only the link and its cookie are read, never a person's or a
    # program's credential.
    ("post", "/v1/public/links/{token}/open"),
    ("get", "/v1/public/links/{token}/document"),
    ("get", "/v1/public/links/{token}/file"),
    ("get", "/v1/public/links/{token}/pages/{page_no}/image"),
}


def test_every_other_route_refuses_a_program(home: Household, client: TestClient) -> None:
    contract = client.get("/openapi.json").json()
    served = []
    for route, operations in contract["paths"].items():
        for method in operations:
            if (method, route) in OPEN_TO_PROGRAMS | PUBLIC or route.startswith("/v1/suite/"):
                continue
            url = route.replace("{page_no}", "1")
            for name in ("document_id", "tag_id", "rule_id", "link_id", "source_id", "token"):
                url = url.replace("{" + name + "}", str(home.ann_doc))
            answer = client.request(method, url, headers=home.as_(home.ann))
            # 503: a route that is declared and not built serves nothing to anybody.
            if answer.status_code not in (401, 403, 503):
                served.append((method, route, answer.status_code))

    assert served == [], served


def test_the_feed_refuses_the_chat_token(home: Household, client: TestClient) -> None:
    answer = client.get("/v1/suite/assets", headers=bearer(home.token))

    assert refused(answer) == (403, "forbidden")


# Row: header missing where the principal owns nothing itself -> 400.


def test_the_person_must_be_named(home: Household, client: TestClient) -> None:
    answer = client.get("/v1/documents", headers=bearer(home.token))

    assert refused(answer) == (400, "on_behalf_of_required")


# Row: header malformed, repeated, or sent with a person's credential -> 400.


@pytest.mark.parametrize("value", ["ann", "", "1234", "not-a-uuid-at-all"])
def test_a_person_is_named_by_uuid_only(home: Household, client: TestClient, value: str) -> None:
    answer = client.get("/v1/documents", headers={**bearer(home.token), ON_BEHALF: value})

    assert refused(answer) == (400, "on_behalf_of_invalid")


def test_two_names_are_refused(home: Household, client: TestClient) -> None:
    headers = [
        ("authorization", f"Bearer {home.token}"),
        (ON_BEHALF, str(home.ann)),
        (ON_BEHALF, str(home.bob)),
    ]

    answer = client.get("/v1/documents", headers=headers)

    assert refused(answer) == (400, "on_behalf_of_invalid")


def test_a_person_cannot_switch_person(
    harness: Harness, home: Household, client: TestClient
) -> None:
    session = harness.sign_in(client, "ann")

    answer = client.get("/v1/documents", headers={**session, ON_BEHALF: str(home.bob)})

    assert answer.status_code == 400
    assert answer.json()["code"] == "on_behalf_of_invalid"


# Row: no grant, revoked grant, unknown person, disabled person -> 403, one answer.


def test_every_person_that_is_not_granted_answers_the_same(
    harness: Harness, home: Household, client: TestClient
) -> None:
    ungranted = client.get("/v1/documents", headers=home.as_(home.carl))
    unknown = client.get("/v1/documents", headers=home.as_(uuid.uuid4()))
    disable(harness, home.bob_key)
    disabled = client.get("/v1/documents", headers=home.as_(home.bob))

    assert {refused(a) for a in (ungranted, unknown, disabled)} == {
        (403, "on_behalf_of_not_allowed")
    }
    assert ungranted.text == unknown.text == disabled.text


def test_a_removed_grant_stops_the_next_request(
    harness: Harness, home: Household, client: TestClient
) -> None:
    assert client.get("/v1/documents", headers=home.as_(home.ann)).status_code == 200
    with harness.engine.begin() as connection:
        connection.execute(
            text("DELETE FROM service_grant WHERE person_id = :p"), {"p": home.ann_key}
        )

    answer = client.get("/v1/documents", headers=home.as_(home.ann))

    assert refused(answer) == (403, "on_behalf_of_not_allowed")


# Row: header on a scope that does not allow delegation -> 403.


def test_the_feed_acts_for_nobody(harness: Harness, home: Household, client: TestClient) -> None:
    feed = token(harness, principal(harness, "opensuite"), "suite", FEED)

    for route in ("/v1/suite/assets", "/v1/service/whoami"):
        answer = client.get(route, headers=bearer(feed, home.ann))
        assert refused(answer) == (403, "on_behalf_of_read_only")


# A7: the person's admin rights never come along.


def test_an_admins_reach_is_not_delegated(
    harness: Harness, home: Household, client: TestClient
) -> None:
    boss_key, boss = harness.person("boss", "admin")
    with harness.engine.begin() as connection:
        connection.execute(
            insert(ServiceGrant).values(principal_id=home.hearth, person_id=boss_key)
        )
        connection.execute(
            update(Document).where(Document.id == home.ann_doc_key).values(visibility="family")
        )
    harness.recompute(home.ann_doc_key)

    answer = client.get(path(home.ann_doc), headers=home.as_(boss))

    assert (answer.status_code, answer.json().get("can_manage")) == (200, False)


# Ask's exclusions: what may not leave the house is not given to a program (plan D7).


def mark_sensitive(harness: Harness, document_id: int, how: str) -> None:
    with harness.engine.begin() as connection:
        if how == "flag":
            connection.execute(
                update(Document).where(Document.id == document_id).values(sensitive=True)
            )
        else:
            tag = connection.execute(
                insert(Tag).values(name="Sensitive").returning(Tag.id)
            ).scalar()
            connection.execute(insert(DocumentTag).values(document_id=document_id, tag_id=tag))


@pytest.mark.parametrize("how", ["flag", "tag"])
def test_a_sensitive_document_is_not_given_to_a_program(
    harness: Harness, home: Household, client: TestClient, how: str
) -> None:
    mark_sensitive(harness, home.ann_doc_key, how)
    session = harness.sign_in(client, "ann")

    for suffix in ("/file", "/pages"):
        url = path(home.ann_doc) + suffix
        assert client.get(url, headers=home.as_(home.ann)).status_code == 404
        assert client.get(url, headers=session).status_code == 200
    assert client.get("/v1/documents", headers=home.as_(home.ann)).json()["items"] == []
    assert len(client.get("/v1/documents", headers=session).json()["items"]) == 1
    # The tool reads this to say why it shows nothing.
    assert client.get(path(home.ann_doc), headers=home.as_(home.ann)).status_code == 200


def test_a_person_who_turned_ask_off_is_not_read_by_a_program(
    harness: Harness, home: Household, client: TestClient
) -> None:
    with harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE person SET ask_enabled = 0 WHERE id = :p"), {"p": home.ann_key}
        )

    answer = client.get(path(home.ann_doc) + "/file", headers=home.as_(home.ann))

    assert answer.status_code == 404


def search_sql(harness: Harness, client: TestClient, headers: dict[str, str]) -> str:
    """The statements one search sends. SQLite cannot run them; what they ask is enough."""
    sent: list[str] = []

    def keep(*arguments: Any) -> None:
        sent.append(arguments[2])

    event.listen(harness.engine, "before_cursor_execute", keep)
    try:
        client.get("/v1/search?q=boiler", headers=headers)
    finally:
        event.remove(harness.engine, "before_cursor_execute", keep)
    # Word search: BM25 for plain words, the word index for operators.
    words = ("to_bm25query", "websearch_to_tsquery")
    return "\n".join(s for s in sent if any(w in s for w in words))


def test_search_of_a_program_leaves_out_what_may_not_leave(
    harness: Harness, home: Household, client: TestClient
) -> None:
    program = search_sql(harness, client, home.as_(home.ann))
    person = search_sql(harness, client, harness.sign_in(client, "ann"))

    for clause in ("document.sensitive IS 0", "person.ask_enabled IS 1", "twin.sensitive IS 1"):
        assert clause in program
        assert clause not in person


# A11: the same token for two people never crosses over.


def test_search_runs_as_the_named_person(
    harness: Harness, home: Household, client: TestClient
) -> None:
    asked: list[int] = []

    class Recording(FakeRepo):
        async def lexical(self, reading: Any, q: str, limit: int) -> list[Any]:
            asked.append(reading.person_id)
            return []

    harness.app.dependency_overrides[search_repo] = lambda: Recording(lexical=[candidate(1)])

    for person in (home.ann, home.bob):
        assert client.get("/v1/search?q=boiler", headers=home.as_(person)).status_code == 200

    assert asked == [home.ann_key, home.bob_key]


# Row: too many requests -> 429 with Retry-After; A15: one person's bucket is not the other's.


def test_one_persons_limit_leaves_the_other_alone(home: Household, client: TestClient) -> None:
    codes = [
        client.get("/v1/documents", headers=home.as_(home.ann)).status_code for _ in range(120)
    ]
    over = client.get("/v1/documents", headers=home.as_(home.ann))
    other = client.get("/v1/documents", headers=home.as_(home.bob))

    assert set(codes) == {200}
    assert refused(over) == (429, "rate_limited")
    assert int(over.headers["retry-after"]) >= 1
    assert other.status_code == 200


# Section 4.4: who am I. It is also where the admin reads the ids for the tool's `people` setting.


def test_whoami_names_the_principal_its_scopes_and_people(
    harness: Harness, home: Household, client: TestClient
) -> None:
    disable(harness, home.bob_key)

    answer = client.get("/v1/service/whoami", headers=bearer(home.token))

    body = answer.json()
    assert answer.status_code == 200, body
    assert body["principal"]["name"] == "hearth"
    uuid.UUID(body["principal"]["id"])
    assert body["scopes"] == list(HEARTH)
    assert body["expires_at"]
    assert body["people"] == [{"id": str(home.ann), "display_name": "Ann"}]


def test_whoami_is_for_programs(harness: Harness, home: Household, client: TestClient) -> None:
    session = harness.sign_in(client, "ann")

    assert client.get("/v1/service/whoami", headers=session).status_code == 401
    assert client.get("/v1/service/whoami").status_code == 401


# Section 7 and A14: refusals are recorded with their code, capped, and never with the token.


def test_refusals_are_recorded_without_the_token(
    home: Household, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    for _ in range(15):
        client.get("/v1/documents", headers=home.as_(home.carl))

    rows = home.harness.rows(
        "SELECT actor_principal_id, detail FROM audit_event WHERE action = 'service_refused'"
    )
    assert len(rows) == 10
    assert {row[0] for row in rows} == {home.hearth}
    assert "on_behalf_of_not_allowed" in str(rows[0][1])
    assert home.token not in caplog.text + str(rows)


def test_the_last_use_is_kept_coarsely(home: Household, client: TestClient) -> None:
    sql = "SELECT last_used_at FROM service_token"
    client.get("/v1/documents", headers=home.as_(home.ann))
    first = home.harness.rows(sql)[0][0]
    client.get("/v1/documents", headers=home.as_(home.ann))
    second = home.harness.rows(sql)[0][0]

    assert first is not None
    assert second == first
