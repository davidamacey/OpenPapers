"""Tags, the rules that set them, tags on documents and at upload, and the years."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from openpapers.db.models import Document
from openpapers.repos.blobs import inherited_sensitive

Headers = dict[str, str]


@pytest.fixture
def admin(harness: Harness, client: TestClient) -> Headers:
    harness.person("ada", "admin")
    return harness.sign_in(client, "ada")


@pytest.fixture
def ann(harness: Harness, client: TestClient) -> tuple[int, Headers]:
    key, _ = harness.person("ann")
    return key, harness.sign_in(client, "ann")


def _tag(client: TestClient, headers: Headers, name: str) -> str:
    answer = client.post("/v1/tags", headers=headers, json={"name": name})
    assert answer.status_code == 200, answer.text
    return str(answer.json()["id"])


def _names(client: TestClient, headers: Headers, path: str = "/v1/tags") -> list[str]:
    return [item["name"] for item in client.get(path, headers=headers).json()["items"]]


def test_a_tag_is_made_once_whatever_its_case(client: TestClient, ann: tuple[int, Headers]) -> None:
    _, headers = ann
    _tag(client, headers, "  House   papers ")
    again = client.post("/v1/tags", headers=headers, json={"name": "house papers"})
    _tag(client, headers, "Sensitive")

    assert again.status_code == 409
    assert _names(client, headers) == ["House papers", "sensitive"]


def test_a_child_makes_no_tags_and_only_an_admin_changes_them(
    harness: Harness, client: TestClient, ann: tuple[int, Headers], admin: Headers
) -> None:
    _, headers = ann
    harness.person("kim", "child", team="kids")
    kim = harness.sign_in(client, "kim")
    tag = _tag(client, headers, "house")

    assert client.post("/v1/tags", headers=kim, json={"name": "x"}).status_code == 403
    assert client.patch(f"/v1/tags/{tag}", headers=headers, json={"name": "h"}).status_code == 403
    assert client.delete(f"/v1/tags/{tag}", headers=headers).status_code == 403
    renamed = client.patch(f"/v1/tags/{tag}", headers=admin, json={"name": "home"})
    assert renamed.json()["name"] == "home"
    assert client.delete(f"/v1/tags/{tag}", headers=admin).status_code == 204
    assert _names(client, headers) == []


def test_the_sensitive_tag_is_neither_renamed_nor_removed(
    client: TestClient, admin: Headers
) -> None:
    tag = _tag(client, admin, "sensitive")

    assert client.patch(f"/v1/tags/{tag}", headers=admin, json={"name": "a"}).status_code == 403
    assert client.delete(f"/v1/tags/{tag}", headers=admin).status_code == 403


def test_the_tags_of_a_document_are_replaced_by_who_may_edit_it(
    harness: Harness, client: TestClient, ann: tuple[int, Headers]
) -> None:
    owner, headers = ann
    harness.person("bob")
    _, document = harness.document(owner, visibility="family")
    bob = harness.sign_in(client, "bob")
    path = f"/v1/documents/{document}/tags"
    house, car = _tag(client, headers, "house"), _tag(client, headers, "car")

    client.put(path, headers=headers, json={"tag_ids": [house, car]})
    client.put(path, headers=headers, json={"tag_ids": [car]})

    assert _names(client, bob, path) == ["car"]
    assert client.put(path, headers=bob, json={"tag_ids": []}).status_code == 403
    assert [r[0] for r in harness.rows("SELECT revision FROM document")] == [3]
    missing = client.put(path, headers=headers, json={"tag_ids": [str(UUID(int=5))]})
    assert missing.status_code == 400


def test_tags_of_a_document_outside_access_are_not_found(
    harness: Harness, client: TestClient, ann: tuple[int, Headers]
) -> None:
    owner, _ = ann
    _, document = harness.document(owner)
    harness.person("bob")
    bob = harness.sign_in(client, "bob")

    assert client.get(f"/v1/documents/{document}/tags", headers=bob).status_code == 404


def test_only_who_manages_a_document_takes_the_sensitive_tag_off(
    harness: Harness, client: TestClient, ann: tuple[int, Headers]
) -> None:
    owner, headers = ann
    key, document = harness.document(owner, filename="mail.eml")
    child, _ = harness.document(owner, content=b"attached", filename="scan.pdf")
    with harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE document SET parent_id = :p WHERE id = :c"), {"p": key, "c": child}
        )
    _, bob_id = harness.person("bob")
    bob = harness.sign_in(client, "bob")
    client.post(
        f"/v1/documents/{document}/shares",
        headers=headers,
        json={"person_id": str(bob_id), "permission": "edit"},
    )
    path = f"/v1/documents/{document}/tags"
    sensitive = _tag(client, headers, "sensitive")

    assert client.put(path, headers=bob, json={"tag_ids": [sensitive]}).status_code == 200
    tagged = "SELECT document_id FROM document_tag ORDER BY 1"
    assert [r[0] for r in harness.rows(tagged)] == [key, child]
    assert client.put(path, headers=bob, json={"tag_ids": []}).status_code == 403
    assert client.put(path, headers=headers, json={"tag_ids": []}).status_code == 200
    assert harness.rows(tagged) == []


def test_tags_given_at_upload_are_on_the_new_document(
    harness: Harness, client: TestClient, ann: tuple[int, Headers]
) -> None:
    _, headers = ann
    house = _tag(client, headers, "house")

    answer = client.post(
        f"/v1/uploads?tag={house}", headers=headers, files={"file": ("a.pdf", b"%PDF a")}
    )
    unknown = client.post(
        f"/v1/uploads?tag={UUID(int=5)}", headers=headers, files={"file": ("b.pdf", b"%PDF b")}
    )

    assert answer.status_code == 202, answer.text
    path = f"/v1/documents/{answer.json()['document']['id']}/tags"
    assert _names(client, headers, path) == ["house"]
    assert unknown.status_code == 400
    assert len(harness.rows("SELECT id FROM document")) == 1


def test_an_attachment_of_a_sensitively_tagged_email_is_born_sensitive(
    harness: Harness, client: TestClient, ann: tuple[int, Headers]
) -> None:
    owner, headers = ann
    _, tagged = harness.document(owner, content=b"a", filename="a.eml")
    harness.document(owner, content=b"b", filename="b.eml")
    client.put(
        f"/v1/documents/{tagged}/tags",
        headers=headers,
        json={"tag_ids": [_tag(client, headers, "SENSITIVE")]},
    )

    # What ``link_attachment`` copies to a child document.
    with harness.engine.connect() as connection:
        found = connection.execute(select(Document.id, inherited_sensitive())).all()

    assert sorted((key, bool(marked)) for key, marked in found) == [(1, True), (2, False)]


def test_rules_are_written_by_admins_and_checked(
    client: TestClient, ann: tuple[int, Headers], admin: Headers
) -> None:
    _, headers = ann
    tag = _tag(client, headers, "car")
    body: dict[str, Any] = {"match": "POL-\\d+", "algorithm": "regex", "tag_id": tag}

    assert client.post("/v1/tag-rules", headers=headers, json=body).status_code == 403
    made = client.post("/v1/tag-rules", headers=admin, json=body)
    broken = client.post("/v1/tag-rules", headers=admin, json=body | {"match": "("})

    assert made.status_code == 200, made.text
    assert broken.status_code == 400
    path = f"/v1/tag-rules/{made.json()['id']}"
    changed = client.patch(path, headers=admin, json={"enabled": False, "algorithm": "exact"})
    assert (changed.json()["enabled"], changed.json()["algorithm"]) == (False, "exact")
    assert [r["tag_id"] for r in client.get("/v1/tag-rules", headers=headers).json()["items"]] == [
        tag
    ]
    assert client.delete(path, headers=admin).status_code == 204
    assert client.get("/v1/tag-rules", headers=headers).json()["items"] == []


def test_the_years_of_the_library_are_those_of_what_one_may_read(
    harness: Harness, client: TestClient, ann: tuple[int, Headers]
) -> None:
    owner, headers = ann
    other, _ = harness.person("bob")
    harness.document(owner, content=b"a")
    harness.document(owner, content=b"b")
    harness.document(other, content=b"c")
    with harness.engine.begin() as connection:
        connection.execute(text("UPDATE document SET doc_date = '2019-05-01' WHERE id = 1"))
        connection.execute(
            text("UPDATE document SET added_at = '2026-01-01 10:00:00' WHERE id = 2")
        )
        connection.execute(text("UPDATE document SET doc_date = '2001-05-01' WHERE id = 3"))

    assert client.get("/v1/library/years", headers=headers).json() == {"years": [2026, 2019]}
