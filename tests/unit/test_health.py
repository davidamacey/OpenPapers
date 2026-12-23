"""The skeleton's answers: alive, not ready yet, and no cross-origin headers."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from openpapers.main import create_app
from openpapers.settings import Settings


# The real resources: nothing connects until a route needs it.
@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(
        create_app(Settings(store_dir=tmp_path, models_dir=tmp_path / "no-models"))
    ) as started:
        yield started


def test_healthz_answers_ok(client: TestClient) -> None:
    answer = client.get("/healthz")

    assert answer.status_code == 200
    assert answer.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/v1/session/gate"),
        ("GET", "/v1/links"),
    ],
)
def test_a_part_not_built_yet_answers_not_ready(client: TestClient, method: str, path: str) -> None:
    answer = client.request(method, path)

    assert answer.status_code == 503
    assert answer.json()["code"] == "not_ready"
    assert answer.headers["retry-after"] == "60"


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/search"),
        ("POST", "/v1/ask"),
        ("GET", "/v1/status"),
        ("GET", "/v1/documents/01890000-0000-7000-8000-000000000000/email"),
    ],
)
def test_search_and_ask_want_a_signed_in_person(client: TestClient, method: str, path: str) -> None:
    answer = client.request(method, path)

    assert answer.status_code == 401
    assert answer.json()["code"] == "signin_required"


def test_no_cross_origin_header_is_sent(client: TestClient) -> None:
    answer = client.get("/healthz", headers={"origin": "http://elsewhere.example"})

    assert not [name for name in answer.headers if name.startswith("access-control-")]


def test_the_app_does_not_start_without_a_store() -> None:
    with pytest.raises(ValidationError), TestClient(create_app()):
        pass


@pytest.mark.usefixtures("client")
def test_the_server_writes_no_access_log() -> None:
    # Its lines hold query strings: search words and cursors.
    assert logging.getLogger("uvicorn.access").disabled
