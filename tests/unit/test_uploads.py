"""Uploads: streamed to staging, bounded, deduplicated per person and queued by name."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient

from openpapers.services.uploads import clean_filename

CONTENT = b"%PDF-1.7 a synthetic lease"


def send(
    client: TestClient,
    headers: dict[str, str],
    content: bytes = CONTENT,
    name: str = "lease.pdf",
    query: str = "",
) -> tuple[int, dict[str, Any]]:
    answer = client.post(f"/v1/uploads{query}", headers=headers, files={"file": (name, content)})
    return answer.status_code, answer.json()


def staged(harness: Harness) -> list[Path]:
    return list((harness.settings.store_dir / "staging").glob("*"))


@pytest.fixture
def ann(harness: Harness, client: TestClient) -> dict[str, str]:
    harness.person("ann")
    return harness.sign_in(client, "ann")


def test_an_upload_is_staged_recorded_and_queued(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    status, body = send(client, ann)

    assert status == 202, body
    assert body["state"] == "new"
    document = body["document"]
    assert isinstance(document, dict)
    assert (document["title"], document["visibility"], document["mine"]) == (
        "lease",
        "private",
        True,
    )
    [part] = staged(harness)
    assert part.suffix == ".part"
    assert part.read_bytes() == CONTENT
    assert harness.queue.sent == [
        (
            "openpapers.pipeline.tasks.store",
            {"sha256": hashlib.sha256(CONTENT).hexdigest(), "staged": part.name},
            "ingest",
        )
    ]
    assert harness.rows("SELECT COUNT(*) FROM doc_reader")[0][0] == 1


def test_a_file_over_the_cap_is_413_and_leaves_nothing(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    status, body = send(client, ann, content=b"x" * (1024 * 1024 + 1))

    assert (status, body["code"]) == (413, "too_large")
    assert staged(harness) == []
    assert harness.rows("SELECT COUNT(*) FROM document")[0][0] == 0


def test_a_streamed_body_over_the_cap_is_413(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    def body() -> Iterator[bytes]:
        yield b'--b\r\ncontent-disposition: form-data; name="file"; filename="a"\r\n\r\n'
        for _ in range(40):
            yield b"x" * 65536

    answer = client.post(
        "/v1/uploads",
        headers={**ann, "content-type": "multipart/form-data; boundary=b"},
        content=body(),
    )

    assert answer.status_code == 413
    assert staged(harness) == []


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {"json": {"file": "x"}},
        {"files": {"other": ("a.pdf", b"x")}},
        {"files": [("file", ("a.pdf", b"x")), ("file", ("b.pdf", b"y"))]},
        {"files": {"file": ("empty.pdf", b"")}},
    ],
)
def test_anything_but_one_file_is_refused(
    harness: Harness, client: TestClient, ann: dict[str, str], request_kwargs: dict[str, Any]
) -> None:
    answer = client.post("/v1/uploads", headers=ann, **request_kwargs)

    assert answer.status_code == 400
    assert staged(harness) == []


def test_the_same_bytes_again_are_a_duplicate_unless_both_are_kept(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    _, first = send(client, ann)

    status, body = send(client, ann, name="copy.pdf")

    assert (status, body["code"]) == (409, "duplicate")
    assert body["document"]["id"] == first["document"]["id"]
    assert len(staged(harness)) == 1

    status, _ = send(client, ann, query="?keep_both=true")

    assert status == 202
    assert harness.rows("SELECT COUNT(*) FROM document")[0][0] == 2
    assert harness.rows("SELECT COUNT(*) FROM blob")[0][0] == 1


def test_another_persons_copy_is_not_a_duplicate(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    send(client, ann)
    harness.person("bob")

    status, _ = send(client, harness.sign_in(client, "bob"))

    assert status == 202
    assert harness.rows("SELECT COUNT(*) FROM blob")[0][0] == 1


def test_a_blob_already_processed_is_not_queued_again(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    owner, _ = harness.person("bob")
    harness.document(owner, content=CONTENT)

    status, body = send(client, ann)

    assert (status, body["state"]) == (202, "ready")
    assert harness.queue.sent == []
    assert staged(harness) == []


def test_a_queue_that_is_down_leaves_no_document_and_no_file(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    harness.queue.down = True

    status, body = send(client, ann)

    assert (status, body["code"]) == (503, "not_ready")
    assert staged(harness) == []
    assert harness.rows("SELECT COUNT(*) FROM document")[0][0] == 0
    assert harness.rows("SELECT COUNT(*) FROM blob")[0][0] == 0


def test_a_child_cannot_upload_into_family(harness: Harness, client: TestClient) -> None:
    harness.person("kim", "child", team="kids")
    headers = harness.sign_in(client, "kim")

    status, _ = send(client, headers, query="?visibility=family")

    assert status == 403
    assert send(client, headers)[0] == 202


def test_a_family_upload_is_readable_by_the_family(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    harness.person("bob")
    _, body = send(client, ann, query="?visibility=family")

    answer = client.get(
        f"/v1/documents/{body['document']['id']}",
        headers=harness.sign_in(client, "bob"),
    )

    assert answer.status_code == 200


def test_a_new_version_becomes_current(
    harness: Harness, client: TestClient, ann: dict[str, str]
) -> None:
    _, first = send(client, ann)
    path = f"/v1/documents/{first['document']['id']}/versions"

    same = client.post(path, headers=ann, files={"file": ("lease.pdf", CONTENT)})
    newer = client.post(path, headers=ann, files={"file": ("lease-2.pdf", CONTENT + b" v2")})
    versions = client.get(path, headers=ann).json()["items"]

    assert (same.status_code, same.json()["code"]) == (409, "duplicate")
    assert newer.status_code == 202, newer.text
    assert newer.json()["document"]["filename"] == "lease-2.pdf"
    assert newer.json()["document"]["revision"] == 2
    assert [(v["version_no"], v["current"]) for v in versions] == [(2, True), (1, False)]
    assert len(harness.queue.sent) == 2


@pytest.mark.parametrize(
    ("raw", "cleaned"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\temp\\scan.pdf", "scan.pdf"),
        ("a\x00b\n.pdf", "ab.pdf"),
        ("...", "document"),
    ],
)
def test_a_file_name_keeps_only_its_last_part(raw: str, cleaned: str) -> None:
    assert clean_filename(raw) == cleaned
