"""The committed answers OpenSuite's contract test reads (``tests/fixtures/suite/``).

Each is what this API answers about synthetic documents with fixed ids and times. After a change
of the feed: ``UPDATE_SUITE_FIXTURES=1 pytest tests/unit/test_suite_fixtures.py``.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from api_harness import Harness
from fastapi.testclient import TestClient
from service_setup import FEED, bearer, chunk, harness_blob, principal, token
from sqlalchemy import insert, update

from openpapers.db.models import Document, Page, Person, ProcessingRun, ServicePrincipal

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "suite"
SCHEMA = "contracts/suite-feed.schema.json#/$defs/"


def _id(number: int) -> uuid.UUID:
    return uuid.UUID(f"00000000-0000-7000-8000-{number:012d}")


def _at(day: int) -> datetime:
    return datetime(2026, 1, day, 9, 30, tzinfo=UTC)


class House:
    """A manual in the feed, a letter in it, and a bill that was narrowed out of it."""

    def __init__(self, harness: Harness) -> None:
        ann, _ = harness.person("ann")
        opensuite = principal(harness, "opensuite", [ann])
        self.token = token(harness, opensuite, "suite", FEED, expires_at=datetime(2099, 1, 1))
        manual, _ = harness.document(ann, visibility="family", content=b"manual", pages=2)
        letter, _ = harness.document(ann, visibility="household", content=b"letter", pages=1)
        bill, _ = harness.document(ann, visibility="family", content=b"bill")
        chunk(harness, manual, 0, [(1, "Bleed the radiator.")], heading="Boiler > Care")
        chunk(harness, manual, 1, [(1, "| part | price |")], kind="table", heading="Boiler > Parts")
        chunk(harness, manual, 2, [(2, "Read from the scan.")])
        chunk(harness, letter, 0, [(1, "From: the plumber")], kind="email_header")
        blob = harness_blob(harness, manual)
        with harness.engine.begin() as connection:
            connection.execute(update(Person).where(Person.id == ann).values(public_id=_id(1)))
            connection.execute(
                update(ServicePrincipal)
                .where(ServicePrincipal.id == opensuite)
                .values(public_id=_id(2))
            )
            connection.execute(
                insert(ProcessingRun).values(blob_id=blob, stage="layout", state="done")
            )
            connection.execute(update(Page).where(Page.page_no == 2).values(text_source="ocr"))
            for key, number, title, day, more in (
                (manual, 11, "Boiler manual", 3, {"doc_date": date(2025, 11, 20), "revision": 4}),
                (letter, 12, "Letter from the plumber", 4, {}),
                (bill, 13, "Water bill", 5, {"visibility": "private", "revision": 2}),
            ):
                connection.execute(
                    update(Document)
                    .where(Document.id == key)
                    .values(public_id=_id(number), title=title, updated_at=_at(day), **more)
                )
        # The bill was the family's once: the audit log is how the feed knows.
        with harness.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO audit_event (action, document_id, detail)"
                f" VALUES ('unshare', {bill}, '{{\"visibility\": \"private\"}}')"
            )


def answers(client: TestClient, house: House) -> dict[str, tuple[str, Any]]:
    """The fixture files: the schema of each and the answer of the API."""
    headers = bearer(house.token)

    def get(path: str, expected: int = 200) -> Any:
        answer = client.get(path, headers=headers)
        assert answer.status_code == expected, answer.text
        return answer.json()

    refused = client.get("/v1/suite/assets", headers=bearer("opst_" + "n" * 43))
    return {
        "assets.json": ("FeedPage", get("/v1/suite/assets?limit=1")),
        "asset.json": ("FeedAsset", get(f"/v1/suite/assets/{_id(11)}")),
        "asset_email.json": ("FeedAsset", get(f"/v1/suite/assets/{_id(12)}")),
        "deleted.json": ("DeletedPage", get("/v1/suite/deleted?since=2026-01-01T00:00:00Z")),
        "whoami.json": ("Whoami", get("/v1/service/whoami")),
        "not_found.json": ("ErrorBody", get(f"/v1/suite/assets/{_id(13)}", 404)),
        "unauthorized.json": ("ErrorBody", refused.json()),
    }


def test_the_committed_answers_are_what_the_api_says(harness: Harness, client: TestClient) -> None:
    made = answers(client, House(harness))
    if os.environ.get("UPDATE_SUITE_FIXTURES"):
        FIXTURES.mkdir(parents=True, exist_ok=True)
        for name, (model, body) in made.items():
            provenance = {
                "producer": "OpenPapers; its own API on synthetic documents"
                " (tests/unit/test_suite_fixtures.py). The commit is the one that last changed"
                " this file.",
                "schema": SCHEMA + model,
            }
            text = json.dumps({"provenance": provenance, "body": body}, indent=2)
            (FIXTURES / name).write_text(text + "\n", encoding="utf-8")

    schema = json.loads((FIXTURES.parents[2] / "contracts/suite-feed.schema.json").read_text())
    for name, (model, body) in made.items():
        committed = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
        assert committed["body"] == body, name
        assert committed["provenance"]["schema"] == SCHEMA + model
        assert model in schema["$defs"]
    assert made["assets.json"][1]["next_cursor"]


def test_the_committed_thumbnail_is_served_as_a_jpeg(harness: Harness, client: TestClient) -> None:
    house = House(harness)
    committed = (FIXTURES / "thumbnail.jpg").read_bytes()
    sha256 = harness.rows("SELECT lower(hex(sha256)) FROM blob ORDER BY id LIMIT 1")[0][0]
    folder = harness.settings.store_dir / "derived" / sha256 / "r1" / "thumbs"
    folder.mkdir(parents=True)
    (folder / "1.jpg").write_bytes(committed)

    answer = client.get(f"/v1/suite/assets/{_id(11)}/thumbnail", headers=bearer(house.token))

    assert answer.status_code == 200
    assert answer.headers["content-type"] == "image/jpeg"
    assert answer.content == committed
    assert committed.startswith(b"\xff\xd8\xff")
