"""``/v1/sources``: admins only; folders stay below the mounted places."""

from __future__ import annotations

from api_harness import Harness
from fastapi.testclient import TestClient

FOLDER = {"kind": "library", "name": "Docs", "root": "/libraries/docs"}


def admin(harness: Harness, client: TestClient) -> dict[str, str]:
    harness.person("ada", "admin")
    return harness.sign_in(client, "ada")


def test_only_an_admin_sees_or_changes_sources(harness: Harness, client: TestClient) -> None:
    harness.person("bo")
    member = harness.sign_in(client, "bo")

    assert client.get("/v1/sources").status_code == 401
    assert client.get("/v1/sources", headers=member).status_code == 403
    assert client.post("/v1/sources", json=FOLDER, headers=member).status_code == 403


def test_a_folder_is_added_scanned_and_switched_off(harness: Harness, client: TestClient) -> None:
    headers = admin(harness, client)

    added = client.post("/v1/sources", json=FOLDER, headers=headers)
    again = client.post("/v1/sources", json=FOLDER, headers=headers)
    source = added.json()
    scanned = client.post(f"/v1/sources/{source['id']}/scan", headers=headers)
    off = client.patch(f"/v1/sources/{source['id']}", json={"enabled": False}, headers=headers)
    listed = client.get("/v1/sources", headers=headers).json()

    assert (added.status_code, again.status_code, scanned.status_code) == (201, 409, 202)
    assert off.json()["enabled"] is False
    assert [item["name"] for item in listed["items"]] == ["Docs"]
    ((name, kwargs, queue),) = harness.queue.sent
    assert (name.rsplit(".", 1)[-1], queue, list(kwargs)) == (
        "scan_source",
        "ingest",
        ["source_id"],
    )


def test_a_folder_outside_the_mounts_is_refused(harness: Harness, client: TestClient) -> None:
    headers = admin(harness, client)
    bad = ["/run/secrets", "/libraries", "/libraries/../run/secrets", "libraries/x", "/scanner/x"]

    answers = [
        client.post("/v1/sources", json=FOLDER | {"root": root}, headers=headers).status_code
        for root in bad
    ]

    assert answers == [400] * len(bad)
