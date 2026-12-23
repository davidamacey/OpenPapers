"""``GET /v1/status``: counts and codes of the pipeline, for anybody signed in."""

from __future__ import annotations

from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text


def test_the_pipeline_is_counted_by_stage_state_and_code(
    harness: Harness, client: TestClient
) -> None:
    owner, _ = harness.person("ann")
    harness.document(owner, content=b"one")
    harness.document(owner, content=b"two")
    with harness.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO processing_run (blob_id, stage, state, error_code) VALUES "
                "(1, 'analyze', 'failed', 'encrypted'), (1, 'ocr', 'done', NULL), "
                "(2, 'ocr', 'waiting_gpu', NULL)"
            )
        )

    answer = client.get("/v1/status", headers=harness.sign_in(client, "ann"))

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert sorted((c["stage"], c["state"], c["count"]) for c in body["counts"]) == [
        ("analyze", "failed", 1),
        ("ocr", "waiting_gpu", 1),
    ]
    assert body["failures"] == [{"stage": "analyze", "error_code": "encrypted", "count": 1}]
    assert body["waiting_gpu"] == 1


def test_the_status_wants_a_signed_in_person(client: TestClient) -> None:
    assert client.get("/v1/status").status_code == 401
