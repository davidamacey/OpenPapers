"""The change feed OpenSuite reads (plan section 16): household documents only, keyset paged."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Any

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from service_setup import FEED, bearer, chunk, harness_blob, principal, token
from sqlalchemy import insert, text, update

from openpapers.db.models import (
    Document,
    DocumentTag,
    Page,
    ProcessingRun,
    Share,
    Tag,
)

ASSETS = "/v1/suite/assets"
DELETED = "/v1/suite/deleted"


class Portal:
    """Ann, Bob, and the portal's token."""

    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.ann_key, self.ann = harness.person("ann")
        self.bob_key, self.bob = harness.person("bob")
        self.headers = bearer(token(harness, principal(harness, "opensuite"), "suite", FEED))
        self.made = 0

    def document(
        self, visibility: str = "family", *, pages: int = 0, day: int | None = None, **values: Any
    ) -> tuple[int, uuid.UUID]:
        self.made += 1
        key, public_id = self.harness.document(
            self.ann_key, visibility=visibility, content=f"doc {self.made}".encode(), pages=pages
        )
        values["updated_at"] = datetime(2026, 1, day or self.made, 12, tzinfo=UTC)
        with self.harness.engine.begin() as connection:
            connection.execute(update(Document).where(Document.id == key).values(**values))
        return key, public_id


@pytest.fixture
def portal(harness: Harness) -> Portal:
    return Portal(harness)


def ids(answer: Any) -> list[str]:
    assert answer.status_code == 200, answer.text
    return [item["external_id"] for item in answer.json()["items"]]


def walk(client: TestClient, portal: Portal, url: str, **query: Any) -> list[str]:
    found: list[str] = []
    cursor = None
    for _ in range(20):
        params = {**query, **({"cursor": cursor} if cursor else {})}
        answer = client.get(url, params=params, headers=portal.headers)
        found += ids(answer)
        cursor = answer.json()["next_cursor"]
        if cursor is None:
            return found
    raise AssertionError("the feed never ends")


def private_ones(portal: Portal) -> list[uuid.UUID]:
    """Every document the feed must never hold."""
    harness = portal.harness
    _, private = portal.document("private")
    shared_key, shared = portal.document("private")
    _, flagged = portal.document(sensitive=True)
    tagged_key, tagged = portal.document()
    _, trashed = portal.document(deleted_at=datetime(2026, 1, 2, tzinfo=UTC))
    with harness.engine.begin() as connection:
        connection.execute(
            insert(Share).values(
                document_id=shared_key,
                person_id=portal.bob_key,
                permission="view",
                created_by=portal.ann_key,
            )
        )
        tag = connection.execute(insert(Tag).values(name="sensitive").returning(Tag.id)).scalar()
        connection.execute(insert(DocumentTag).values(document_id=tagged_key, tag_id=tag))
    harness.recompute(shared_key)
    return [private, shared, flagged, tagged, trashed]


def test_the_feed_holds_family_and_household_documents_only(
    portal: Portal, client: TestClient
) -> None:
    _, family = portal.document("family")
    _, household = portal.document("household")
    hidden = private_ones(portal)

    assert walk(client, portal, ASSETS) == [str(family), str(household)]
    for document in hidden:
        for suffix in ("", "/thumbnail"):
            answer = client.get(f"{ASSETS}/{document}{suffix}", headers=portal.headers)
            assert (answer.status_code, answer.json()["code"]) == (404, "not_found")


def test_an_owner_who_turned_ask_off_is_not_in_the_feed(portal: Portal, client: TestClient) -> None:
    _, document = portal.document()
    with portal.harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE person SET ask_enabled = 0 WHERE id = :p"), {"p": portal.ann_key}
        )

    assert walk(client, portal, ASSETS) == []
    assert client.get(f"{ASSETS}/{document}", headers=portal.headers).status_code == 404


def test_content_also_held_as_sensitive_stays_in(portal: Portal, client: TestClient) -> None:
    _, document = portal.document()
    twin_key, _ = portal.harness.document(portal.bob_key, content=b"doc 1")
    with portal.harness.engine.begin() as connection:
        connection.execute(update(Document).where(Document.id == twin_key).values(sensitive=True))

    assert walk(client, portal, ASSETS) == []
    assert client.get(f"{ASSETS}/{document}", headers=portal.headers).status_code == 404


def test_pages_go_by_time_then_id_and_miss_nothing(portal: Portal, client: TestClient) -> None:
    made = [str(portal.document(day=day)[1]) for day in (3, 1, 1, 2, 1)]

    found = walk(client, portal, ASSETS, limit=2)

    assert found == [made[1], made[2], made[4], made[3], made[0]]


def test_updated_since_is_inclusive(portal: Portal, client: TestClient) -> None:
    _, old = portal.document(day=1)
    _, new = portal.document(day=5)

    found = walk(client, portal, ASSETS, updated_since="2026-01-05T13:00:00+01:00")

    assert found == [str(new)]
    assert str(old) not in found


def test_a_reference_carries_the_revision(portal: Portal, client: TestClient) -> None:
    _, document = portal.document(revision=7)

    item = client.get(ASSETS, headers=portal.headers).json()["items"][0]

    assert item == {
        "external_id": str(document),
        "kind": "document",
        "fingerprint": "7",
        "updated_at": "2026-01-01T12:00:00Z",
    }


@pytest.mark.parametrize("query", ["cursor=nonsense", "limit=0", "limit=201", "updated_since=now"])
def test_a_query_that_cannot_be_read_is_refused(
    portal: Portal, client: TestClient, query: str
) -> None:
    answer = client.get(f"{ASSETS}?{query}", headers=portal.headers)

    assert (answer.status_code, answer.json()["code"]) == (400, "bad_request")


def test_one_lists_cursor_does_not_open_the_other(portal: Portal, client: TestClient) -> None:
    portal.document()
    portal.document()
    cursor = client.get(f"{ASSETS}?limit=1", headers=portal.headers).json()["next_cursor"]

    answer = client.get(DELETED, params={"cursor": cursor}, headers=portal.headers)

    assert (answer.status_code, answer.json()["code"]) == (400, "bad_request")


def test_a_person_does_not_read_the_feed(portal: Portal, client: TestClient) -> None:
    session = portal.harness.sign_in(client, "ann")

    assert client.get(ASSETS, headers=session).status_code == 401
    assert client.get(ASSETS).status_code == 401


def fill(portal: Portal, key: int) -> None:
    chunk(portal.harness, key, 0, [(1, "Boiler manual")], kind="title")
    chunk(
        portal.harness,
        key,
        1,
        [(1, "Bleed the radiator."), (1, "Then refill.")],
        heading="Manual > Care",
    )
    chunk(portal.harness, key, 2, [(1, "| part | price |")], kind="table")
    chunk(portal.harness, key, 3, [(2, "Read by the scanner.")])


def test_an_asset_gives_its_chunks_as_tracks(portal: Portal, client: TestClient) -> None:
    key, document = portal.document(pages=2, doc_date=date(2026, 3, 4), title="Boiler manual")
    fill(portal, key)
    blob = harness_blob(portal.harness, key)
    with portal.harness.engine.begin() as connection:
        connection.execute(update(Page).where(Page.page_no == 2).values(text_source="ocr"))
        connection.execute(insert(ProcessingRun).values(blob_id=blob, stage="layout", state="done"))

    body = client.get(f"{ASSETS}/{document}", headers=portal.headers).json()

    sha256 = portal.harness.rows(
        "SELECT lower(hex(b.sha256)) FROM blob b JOIN document d ON d.current_blob_id = b.id"
        " WHERE d.id = :d",
        d=key,
    )[0][0]
    assert {name: body[name] for name in body if name != "tracks"} == {
        "external_id": str(document),
        "kind": "document",
        "title": "Boiler manual",
        "captured_at": "2026-03-04T12:00:00Z",
        "link": {"page_path": f"/d/{document}"},
        "content_sha256": sha256,
    }
    assert [(track["kind"], track["model"]) for track in body["tracks"]] == [
        ("text", "docling-r1"),
        ("table", "docling-r1"),
        ("ocr", "docling-r1"),
    ]
    assert body["tracks"][0]["items"] == [
        {
            "text": "Bleed the radiator. Then refill.",
            "label": "Manual > Care",
            "page": 1,
            "region": [0.1, 0.2, 0.9, 0.25],
            "origin": "model",
        }
    ]
    assert body["tracks"][2]["items"][0]["text"] == "Read by the scanner."


def test_without_docling_the_engine_is_the_model_and_an_email_has_its_track(
    portal: Portal, client: TestClient
) -> None:
    key, document = portal.document()
    chunk(portal.harness, key, 0, [(1, "From: the plumber")], kind="email_header")

    body = client.get(f"{ASSETS}/{document}", headers=portal.headers).json()

    assert body["captured_at"] is None
    assert [(track["kind"], track["model"]) for track in body["tracks"]] == [("email", "engine-r1")]


def test_the_thumbnail_is_the_first_page(portal: Portal, client: TestClient) -> None:
    key, document = portal.document(pages=1)
    url = f"{ASSETS}/{document}/thumbnail"
    assert client.get(url, headers=portal.headers).status_code == 404
    sha256 = portal.harness.rows(
        "SELECT lower(hex(b.sha256)) FROM blob b JOIN document d ON d.current_blob_id = b.id"
        " WHERE d.id = :d",
        d=key,
    )[0][0]
    folder = portal.harness.settings.store_dir / "derived" / sha256 / "r1" / "thumbs"
    folder.mkdir(parents=True)
    (folder / "1.jpg").write_bytes(b"\xff\xd8\xff synthetic")

    answer = client.get(url, headers=portal.headers)

    assert (answer.status_code, answer.content) == (200, b"\xff\xd8\xff synthetic")
    assert answer.headers["content-type"] == "image/jpeg"
    assert answer.headers["x-content-type-options"] == "nosniff"


def test_what_leaves_the_feed_is_listed_as_deleted(portal: Portal, client: TestClient) -> None:
    changes = {
        "narrowed": {"visibility": "private"},
        "marked": {"sensitive": True},
        "trashed": None,
    }
    session = portal.harness.sign_in(client, "ann")
    gone = []
    for change in changes.values():
        _, document = portal.document()
        url = f"/v1/documents/{document}"
        answer = (
            client.delete(url, headers=session)
            if change is None
            else client.patch(url, headers=session, json=change)
        )
        assert answer.status_code in (200, 204), answer.text
        gone.append(str(document))
    _, stays = portal.document()
    # Never shared: the portal has no business knowing that it existed.
    _, secret = portal.document("private")
    assert client.delete(f"/v1/documents/{secret}", headers=session).status_code == 204
    # SQLite's CURRENT_TIMESTAMP has no fraction and would not compare with a bound time.
    with portal.harness.engine.begin() as connection:
        connection.execute(update(Document).values(updated_at=datetime(2026, 2, 1, tzinfo=UTC)))

    found = walk(client, portal, DELETED, since="2026-01-01T00:00:00Z", limit=2)

    assert sorted(found) == sorted(gone)
    assert str(stays) not in found
    assert str(secret) not in found
    assert walk(client, portal, DELETED, since="2100-01-01T00:00:00Z") == []
    assert walk(client, portal, ASSETS) == [str(stays)]
