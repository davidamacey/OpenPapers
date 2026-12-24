"""A document's bytes: Range, the protective headers and how they are offered."""

from __future__ import annotations

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient

from openpapers.services.files import blob_path, derived_dir, disposition

CONTENT = b"%PDF-1.7 " + bytes(range(200))


@pytest.fixture
def stored(harness: Harness, client: TestClient) -> tuple[str, dict[str, str]]:
    owner, _ = harness.person("ann")
    _, public_id = harness.document(owner, content=CONTENT, pages=2)
    return f"/v1/documents/{public_id}", harness.sign_in(client, "ann")


def test_a_range_is_answered_with_206(
    client: TestClient, stored: tuple[str, dict[str, str]]
) -> None:
    path, headers = stored

    answer = client.get(f"{path}/file", headers={**headers, "range": "bytes=10-19"})

    assert answer.status_code == 206
    assert answer.content == CONTENT[10:20]
    assert answer.headers["content-range"] == f"bytes 10-19/{len(CONTENT)}"
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert answer.headers["content-security-policy"] == "sandbox"
    assert answer.headers["content-type"] == "application/pdf"
    assert answer.headers["content-disposition"] == "inline; filename*=utf-8''invoice.pdf"


def test_the_whole_file_offers_ranges(
    client: TestClient, stored: tuple[str, dict[str, str]]
) -> None:
    path, headers = stored

    answer = client.get(f"{path}/file", headers=headers)

    assert answer.status_code == 200
    assert answer.content == CONTENT
    assert answer.headers["accept-ranges"] == "bytes"


def test_a_range_past_the_end_is_refused(
    client: TestClient, stored: tuple[str, dict[str, str]]
) -> None:
    path, headers = stored

    answer = client.get(f"{path}/file", headers={**headers, "range": "bytes=9999-"})

    assert answer.status_code == 416


@pytest.mark.parametrize(
    ("media_type", "kind"),
    [
        ("application/pdf", "inline"),
        ("image/png", "inline"),
        ("image/svg+xml", "attachment"),
        ("text/html", "attachment"),
    ],
)
def test_only_pdfs_and_raster_images_open_inline(media_type: str, kind: str) -> None:
    assert disposition(media_type, "a b.x").startswith(f"{kind}; filename*=utf-8''a%20b.x")


def test_the_view_of_a_text_pdf_is_the_original_until_one_is_made(
    harness: Harness, client: TestClient, stored: tuple[str, dict[str, str]]
) -> None:
    path, headers = stored
    assert client.get(f"{path}/file?variant=view", headers=headers).content == CONTENT

    sha256 = harness.rows("SELECT sha256 FROM blob")[0][0]
    view = derived_dir(harness.settings.store_dir, sha256, 1) / "view.pdf"
    view.parent.mkdir(parents=True)
    view.write_bytes(b"%PDF made")

    assert client.get(f"{path}/file?variant=view", headers=headers).content == b"%PDF made"


def test_a_file_the_worker_has_not_placed_answers_not_ready(
    harness: Harness, client: TestClient, stored: tuple[str, dict[str, str]]
) -> None:
    path, headers = stored
    blob_path(harness.settings.store_dir, harness.rows("SELECT sha256 FROM blob")[0][0]).unlink()

    answer = client.get(f"{path}/file", headers=headers)

    assert answer.status_code == 503
    assert answer.json()["code"] == "not_ready"


def test_a_page_image_is_cached_by_its_etag(
    harness: Harness, client: TestClient, stored: tuple[str, dict[str, str]]
) -> None:
    path, headers = stored
    sha256 = harness.rows("SELECT sha256 FROM blob")[0][0]
    image = derived_dir(harness.settings.store_dir, sha256, 1) / "thumbs" / "2.jpg"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"\xff\xd8jpeg")

    answer = client.get(f"{path}/pages/2/image?size=thumb", headers=headers)
    again = client.get(
        f"{path}/pages/2/image?size=thumb",
        headers={**headers, "if-none-match": answer.headers["etag"]},
    )

    assert answer.status_code == 200
    assert answer.headers["content-type"] == "image/jpeg"
    assert answer.headers["cache-control"] == "private, max-age=86400"
    assert answer.headers["etag"] == f'"{sha256.hex()}-r1-thumb-2"'
    assert again.status_code == 304
    assert client.get(f"{path}/pages/3/image", headers=headers).status_code == 404
