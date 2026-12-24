"""The duplicates list, and what may be done with a pair."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from openpapers.db.models import SimilarPair

Headers = dict[str, str]


class House:
    """Ann's policy of 2025 and of 2026, and a pair between them."""

    def __init__(self, harness: Harness, client: TestClient) -> None:
        self.harness, self.client = harness, client
        self.ann, _ = harness.person("ann")
        harness.person("bob")
        self.ann_headers = harness.sign_in(client, "ann")
        self.bob_headers = harness.sign_in(client, "bob")
        self.old, self.old_id = harness.document(self.ann, content=b"25", filename="2025.pdf")
        self.new, self.new_id = harness.document(self.ann, content=b"26", filename="2026.pdf")
        self.dates("2025-01-03", "2026-01-04")
        self.pair(1, 2)

    def dates(self, old: str, new: str) -> None:
        with self.harness.engine.begin() as connection:
            for key, day in ((self.old, old), (self.new, new)):
                connection.execute(
                    text("UPDATE document SET doc_date = :d WHERE id = :i"), {"d": day, "i": key}
                )

    def pair(self, a: int, b: int, kind: str = "version") -> None:
        with self.harness.engine.begin() as connection:
            connection.execute(
                insert(SimilarPair).values(a_blob_id=a, b_blob_id=b, score=0.8, kind=kind)
            )

    def listed(self, headers: Headers, query: str = "") -> dict[str, Any]:
        answer = self.client.get(f"/v1/duplicates{query}", headers=headers)
        assert answer.status_code == 200, answer.text
        body: dict[str, Any] = answer.json()
        return body


@pytest.fixture
def house(harness: Harness, client: TestClient) -> House:
    return House(harness, client)


def test_a_pair_names_the_older_and_the_newer_document(house: House) -> None:
    [pair] = house.listed(house.ann_headers)["items"]

    assert pair["kind"] == "version"
    assert (pair["older"]["id"], pair["newer"]["id"]) == (str(house.old_id), str(house.new_id))
    assert pair["can_resolve"] is True


def test_a_pair_is_listed_only_to_who_reads_both(house: House) -> None:
    with house.harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE document SET visibility = 'family' WHERE id = :i"), {"i": house.old}
        )
    house.harness.recompute(house.old)

    assert house.listed(house.bob_headers)["items"] == []


def test_pairs_are_paged_newest_first(house: House) -> None:
    house.harness.document(house.ann, content=b"27", filename="2027.pdf")
    house.pair(2, 3)

    first = house.listed(house.ann_headers, "?limit=1")
    rest = house.listed(house.ann_headers, f"?limit=1&cursor={first['next_cursor']}")

    assert first["items"][0]["newer"]["title"] == "2027"
    assert rest["items"][0]["newer"]["title"] == "2026"
    assert rest["next_cursor"] is None


def test_a_dismissed_pair_stays_away(house: House) -> None:
    [pair] = house.listed(house.ann_headers)["items"]
    path = f"/v1/duplicates/{pair['id']}/dismiss"

    assert house.client.post(path, headers=house.bob_headers).status_code == 404
    assert house.client.post(path, headers=house.ann_headers).status_code == 204
    assert house.listed(house.ann_headers)["items"] == []


def test_making_a_version_keeps_the_older_document_with_the_newer_content(house: House) -> None:
    [pair] = house.listed(house.ann_headers)["items"]

    answer = house.client.post(
        f"/v1/duplicates/{pair['id']}/make-version", headers=house.ann_headers
    )

    assert answer.status_code == 200, answer.text
    assert answer.json()["id"] == str(house.old_id)
    assert answer.json()["filename"] == "2026.pdf"
    assert answer.json()["doc_date"] == "2026-01-04"
    newer = house.client.get(f"/v1/documents/{house.new_id}", headers=house.ann_headers)
    assert newer.status_code == 404
    versions = house.client.get(
        f"/v1/documents/{house.old_id}/versions", headers=house.ann_headers
    ).json()["items"]
    assert [v["version_no"] for v in versions] == [2, 1]
    assert house.listed(house.ann_headers)["items"] == []


def test_a_version_never_widens_who_reads_the_newer_content(house: House) -> None:
    with house.harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE document SET visibility = 'family' WHERE id = :i"), {"i": house.old}
        )
    house.harness.recompute(house.old)
    [pair] = house.listed(house.ann_headers)["items"]

    answer = house.client.post(
        f"/v1/duplicates/{pair['id']}/make-version", headers=house.ann_headers
    )

    assert answer.status_code == 400
    assert UUID(pair["newer"]["id"]) == house.new_id
    assert house.listed(house.ann_headers)["items"]
