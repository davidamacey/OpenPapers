"""An original that is opened or downloaded is on the audit log."""

from __future__ import annotations

import json

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient

EVENTS = "SELECT actor_person_id, action, document_id, detail FROM audit_event ORDER BY id"


@pytest.mark.parametrize(
    ("mime", "action"),
    [("application/pdf", "view"), ("application/zip", "download")],
)
def test_an_original_that_is_fetched_is_recorded(
    harness: Harness, client: TestClient, mime: str, action: str
) -> None:
    owner, _ = harness.person("ann")
    key, public_id = harness.document(owner, filename="secret-name.pdf")
    with harness.engine.begin() as connection:
        connection.exec_driver_sql(f"UPDATE blob SET mime = '{mime}'")
    headers = harness.sign_in(client, "ann")

    answer = client.get(f"/v1/documents/{public_id}/file?variant=original", headers=headers)

    assert answer.status_code == 200
    [(actor, recorded, document, detail)] = harness.rows(EVENTS)
    assert (actor, recorded, document) == (owner, action, key)
    assert json.loads(detail) == {}


def test_the_later_ranges_of_one_read_are_not_recorded_again(
    harness: Harness, client: TestClient
) -> None:
    owner, _ = harness.person("ann")
    _, public_id = harness.document(owner)
    headers = harness.sign_in(client, "ann")
    url = f"/v1/documents/{public_id}/file"

    for wanted in ("bytes=0-3", "bytes=4-7", "bytes=-4"):
        assert client.get(url, headers={**headers, "range": wanted}).status_code == 206

    assert len(harness.rows(EVENTS)) == 1


def test_the_view_copy_and_a_refused_read_are_not_recorded(
    harness: Harness, client: TestClient
) -> None:
    owner, _ = harness.person("ann")
    harness.person("bob")
    _, public_id = harness.document(owner)

    client.get(
        f"/v1/documents/{public_id}/file?variant=view", headers=harness.sign_in(client, "ann")
    )
    refused = client.get(f"/v1/documents/{public_id}/file", headers=harness.sign_in(client, "bob"))

    assert refused.status_code == 404
    assert harness.rows(EVENTS) == []
