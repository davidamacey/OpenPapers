"""``GET /v1/documents/{id}/sheet``: a spreadsheet's grid, for who may read it and nobody else."""

from __future__ import annotations

import hashlib
import json
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

from openpapers.services.files import derived_dir

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
GRID = {"sheets": [{"name": "Budget", "rows": [["Rent", "900"]]}]}


def _spreadsheet(harness: Harness, *, state: str = "ready", mime: str = XLSX) -> UUID:
    """Ann's workbook, with no grid yet."""
    owner, _ = harness.person("ann")
    _, public_id = harness.document(owner, content=b"book", filename="budget.xlsx")
    with harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE blob SET kind = 'office', mime = :m, state = :s"),
            {"m": mime, "s": state},
        )
    return public_id


def _grid(harness: Harness) -> None:
    folder = derived_dir(harness.settings.store_dir, hashlib.sha256(b"book").digest(), 1)
    folder.mkdir(parents=True)
    (folder / "sheet.json").write_text(json.dumps(GRID))


def test_the_grid_is_sent_as_it_was_made_to_the_person_who_may_read_it(
    harness: Harness, client: TestClient
) -> None:
    public_id = _spreadsheet(harness)
    _grid(harness)
    headers = harness.sign_in(client, "ann")

    answer = client.get(f"/v1/documents/{public_id}/sheet", headers=headers)

    assert (answer.status_code, answer.json()) == (200, GRID)
    assert answer.headers["content-type"] == "application/json"
    assert answer.headers["cache-control"] == "private, no-cache"
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"/v1/documents/{public_id}", headers=headers).json()["has_sheet"] is True


def test_another_persons_grid_is_not_there(harness: Harness, client: TestClient) -> None:
    public_id = _spreadsheet(harness)
    _grid(harness)
    harness.person("bob")

    answer = client.get(f"/v1/documents/{public_id}/sheet", headers=harness.sign_in(client, "bob"))

    assert (answer.status_code, answer.json()["code"]) == (404, "not_found")


@pytest.mark.parametrize(
    ("mime", "state", "status"),
    [
        (XLSX, "processing", 503),
        (XLSX, "ready", 404),
        ("application/pdf", "processing", 404),
    ],
    ids=["not-made-yet", "could-not-be-read", "no-spreadsheet"],
)
def test_a_grid_that_is_not_there(
    harness: Harness, client: TestClient, mime: str, state: str, status: int
) -> None:
    public_id = _spreadsheet(harness, mime=mime, state=state)
    headers = harness.sign_in(client, "ann")

    answer = client.get(f"/v1/documents/{public_id}/sheet", headers=headers)

    assert answer.status_code == status
    listed = client.get(f"/v1/documents/{public_id}", headers=headers).json()
    assert listed["has_sheet"] is (mime == XLSX)
