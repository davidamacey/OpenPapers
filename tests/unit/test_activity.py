"""A document's activity: who did what to it, for who manages it."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text


def _walk(client: TestClient, path: str, headers: dict[str, str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    cursor = ""
    for _ in range(20):
        answer = client.get(f"{path}?limit=2{cursor}", headers=headers)
        assert answer.status_code == 200, answer.text
        items += answer.json()["items"]
        if answer.json()["next_cursor"] is None:
            return items
        cursor = f"&cursor={answer.json()['next_cursor']}"
    raise AssertionError("the cursor does not end")


def _event(harness: Harness, document: int, at: str, action: str, **values: object) -> None:
    given = {"actor": None, "detail": "{}", **values}
    with harness.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO audit_event (at, action, document_id, actor_person_id, detail) "
                "VALUES (:at, :action, :document, :actor, :detail)"
            ),
            {"at": f"{at} 00:00:00.000000", "action": action, "document": document, **given},
        )


def test_the_activity_is_newest_first_and_pages_without_losing_events_of_one_moment(
    harness: Harness, client: TestClient
) -> None:
    ann, _ = harness.person("ann")
    document, public_id = harness.document(ann, visibility="family")
    _event(harness, document, "2026-01-01", "view", actor=ann)
    _event(harness, document, "2026-01-02", "share", actor=ann, detail='{"visibility": "family"}')
    _event(harness, document, "2026-01-02", "download", actor=ann)
    _event(harness, document, "2026-01-03", "link_open", detail='{"link": "x"}')
    refused = '{"link": "x", "outcome": "refused"}'
    _event(harness, document, "2026-01-04", "link_open", detail=refused)
    headers = harness.sign_in(client, "ann")

    items = _walk(client, f"/v1/documents/{public_id}/activity", headers)

    assert [(i["at"][:10], i["action"]) for i in items] == [
        ("2026-01-04", "link_open"),
        ("2026-01-03", "link_open"),
        ("2026-01-02", "download"),
        ("2026-01-02", "share"),
        ("2026-01-01", "view"),
    ]
    assert [(i["via_link"], i["refused"]) for i in items[:2]] == [(True, True), (True, False)]
    assert items[0]["actor"] is None
    assert items[3]["actor"]["name"] == "Ann"
    assert items[3]["visibility"] == "family"
    assert not items[4]["via_link"]


def test_only_who_manages_a_document_sees_its_activity(
    harness: Harness, client: TestClient
) -> None:
    ann, _ = harness.person("ann")
    harness.person("bob")
    _, shared = harness.document(ann, visibility="family", content=b"%PDF family")
    _, private = harness.document(ann, content=b"%PDF private")
    bob = harness.sign_in(client, "bob")

    def asked(document: UUID) -> int:
        return client.get(f"/v1/documents/{document}/activity", headers=bob).status_code

    assert (asked(shared), asked(private)) == (403, 404)
