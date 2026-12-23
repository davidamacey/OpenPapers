"""The library's pages and filters, the trash, shares and events."""

from __future__ import annotations

import json
from datetime import date, datetime
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

from openpapers.services.documents import _decode_after


@pytest.fixture
def library(harness: Harness, client: TestClient) -> tuple[list[UUID], dict[str, str]]:
    owner, _ = harness.person("ann")
    ids = [harness.document(owner, content=f"%PDF {n}".encode(), pages=3)[1] for n in range(5)]
    with harness.engine.begin() as connection:
        for n, day in enumerate(("2025-03-01", "2025-01-01", None, "2025-03-01", None)):
            connection.execute(
                text("UPDATE document SET doc_date = :d, added_at = :a WHERE id = :i"),
                {"d": day, "a": f"2026-01-0{n + 1} 10:00:00.000000", "i": n + 1},
            )
    return ids, harness.sign_in(client, "ann")


def walk(client: TestClient, headers: dict[str, str], query: str) -> list[str]:
    seen: list[str] = []
    cursor = ""
    for _ in range(10):
        page = client.get(f"/v1/documents?limit=2&{query}{cursor}", headers=headers).json()
        seen += [item["id"] for item in page["items"]]
        if page["next_cursor"] is None:
            return seen
        cursor = f"&cursor={page['next_cursor']}"
    raise AssertionError("the pages do not end")


@pytest.mark.parametrize(
    ("query", "order"),
    [
        ("sort=added", [4, 3, 2, 1, 0]),
        ("sort=date", [3, 0, 1, 4, 2]),
        ("sort=added&scope=mine", [4, 3, 2, 1, 0]),
        ("scope=shared", []),
        ("from=2025-02-01&to=2025-12-31", [3, 0]),
        ("kind=image", []),
    ],
)
def test_pages_follow_the_cursor_without_gaps(
    client: TestClient,
    library: tuple[list[UUID], dict[str, str]],
    query: str,
    order: list[int],
) -> None:
    ids, headers = library

    assert walk(client, headers, query) == [str(ids[n]) for n in order]


def test_a_cursor_that_was_changed_is_refused(
    client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    _, headers = library
    cursor = client.get("/v1/documents?limit=1", headers=headers).json()["next_cursor"]

    for bad in (cursor[:-2] + "AA", "nonsense"):
        answer = client.get(f"/v1/documents?cursor={bad}", headers=headers)
        assert answer.status_code == 400
    other_sort = client.get(f"/v1/documents?sort=date&cursor={cursor}", headers=headers)
    assert other_sort.status_code == 400


def test_the_pages_of_a_document_are_paged(
    client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    ids, headers = library
    path = f"/v1/documents/{ids[0]}/pages"

    first = client.get(f"{path}?limit=2", headers=headers).json()
    rest = client.get(f"{path}?limit=2&cursor={first['next_cursor']}", headers=headers).json()

    assert [p["page_no"] for p in first["items"] + rest["items"]] == [1, 2, 3]
    assert rest["next_cursor"] is None


def test_a_deleted_document_is_gone_until_restored(
    harness: Harness, client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    ids, headers = library
    path = f"/v1/documents/{ids[0]}"

    assert client.delete(path, headers=headers).status_code == 204
    assert client.get(path, headers=headers).status_code == 404
    assert str(ids[0]) not in walk(client, headers, "sort=added")
    restored = client.post(f"{path}/restore", headers=headers)

    assert restored.status_code == 200
    assert restored.json()["revision"] == 3
    assert client.get(path, headers=headers).status_code == 200
    actions = [row[0] for row in harness.rows("SELECT action FROM audit_event ORDER BY id")]
    assert actions == ["delete", "restore"]


def test_a_null_date_removes_it_and_a_null_title_is_refused(
    client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    ids, headers = library
    path = f"/v1/documents/{ids[0]}"

    cleared = client.patch(path, headers=headers, json={"doc_date": None})

    assert cleared.json()["doc_date"] is None
    assert client.patch(path, headers=headers, json={"title": None}).status_code == 400


def test_a_share_opens_the_document_and_its_removal_closes_it(
    harness: Harness, client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    ids, headers = library
    _, bob = harness.person("bob")
    bobs = harness.sign_in(client, "bob")
    path = f"/v1/documents/{ids[0]}"

    added = client.post(f"{path}/shares", headers=headers, json={"person_id": str(bob)})

    assert added.status_code == 200, added.text
    assert [s["person"]["name"] for s in added.json()["items"]] == ["Bob"]
    assert {p["name"] for p in added.json()["people"]} == {"Ann", "Bob"}
    assert client.get(path, headers=bobs).status_code == 200
    assert walk(client, bobs, "scope=shared") == [str(ids[0])]

    gone = client.delete(f"{path}/shares?person_id={bob}", headers=headers)

    assert gone.status_code == 204
    assert client.get(path, headers=bobs).status_code == 404


@pytest.mark.parametrize("body", [{}, {"team": "kids", "person_id": "x"}])
def test_a_share_names_exactly_one_grantee(
    client: TestClient, library: tuple[list[UUID], dict[str, str]], body: dict[str, str]
) -> None:
    ids, headers = library

    answer = client.post(f"/v1/documents/{ids[0]}/shares", headers=headers, json=body)

    assert answer.status_code == 400


def test_reprocess_queues_the_content(
    harness: Harness, client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    ids, headers = library

    answer = client.post(f"/v1/documents/{ids[0]}/reprocess", headers=headers)

    assert answer.status_code == 202
    [(name, kwargs, queue)] = harness.queue.sent
    assert (name, queue) == ("openpapers.pipeline.tasks.store", "ingest")
    assert (kwargs["staged"], kwargs["reprocess"]) == (None, True)


def test_the_events_of_a_ready_document_end_after_one_state(
    harness: Harness, client: TestClient, library: tuple[list[UUID], dict[str, str]]
) -> None:
    ids, headers = library
    with harness.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO processing_run (blob_id, stage, state, attempts) "
                "VALUES (1, 'analyze', 'done', 1)"
            )
        )

    answer = client.get(f"/v1/documents/{ids[0]}/events", headers=headers)

    assert answer.headers["content-type"].startswith("text/event-stream")
    [data] = [line[6:] for line in answer.text.splitlines() if line.startswith("data: ")]
    assert json.loads(data) == {
        "state": "ready",
        "stages": [{"stage": "analyze", "state": "done", "error_code": None}],
    }


@pytest.mark.parametrize(("sort", "kind"), [("date", date), ("added", datetime)])
def test_a_cursor_is_read_back_as_what_postgres_compares(
    harness: Harness,
    client: TestClient,
    library: tuple[list[UUID], dict[str, str]],
    sort: str,
    kind: type,
) -> None:
    _, headers = library
    page = client.get(f"/v1/documents?limit=1&sort={sort}", headers=headers).json()

    after = _decode_after(harness.resources, page["next_cursor"], sort)

    # A string here is sent to PostgreSQL as VARCHAR, which it will not compare with a date.
    assert after is not None
    assert type(after.value) is kind
