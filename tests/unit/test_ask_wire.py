"""Search and Ask through the application: real sign-in, real audit, the queries replaced."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from search_fakes import FakeRepo, candidate, element

from openpapers.routes.search import search_repo
from tests.fakes.anthropic import FakeAnthropic


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeAnthropic]:
    """The fake, reached as a test stack reaches it: by the SDK's base URL."""
    with FakeAnthropic() as fake:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
        yield fake


def test_ask_streams_sse_and_records_what_was_cited(
    model: FakeAnthropic, tmp_path_factory: pytest.TempPathFactory
) -> None:
    harness = Harness(tmp_path_factory.mktemp("store"), anthropic_api_key="not-a-real-key")
    person, _ = harness.person("ann")
    document, _ = harness.document(person)
    found = candidate(1, document=document)
    harness.app.dependency_overrides[search_repo] = lambda: FakeRepo(
        lexical=[found], elements={1: [element("Serviced every October.")]}
    )

    with TestClient(harness.app) as client:
        headers = harness.sign_in(client, "ann")
        answer = client.post("/v1/ask", json={"q": "When is the boiler serviced?"}, headers=headers)

    assert answer.headers["content-type"].startswith("text/event-stream")
    events = [line[7:] for line in answer.text.splitlines() if line.startswith("event: ")]
    assert events == ["citations", "cite", "delta", "done"]
    assert 'data: {"text":"Serviced every October."}' in answer.text
    assert model.script.requests
    assert harness.rows("SELECT actor_person_id, action, document_id FROM audit_event") == [
        (person, "ask_cited", document)
    ]


def test_search_answers_a_page_and_refuses_a_bad_cursor(harness: Harness) -> None:
    harness.person("ann")
    harness.app.dependency_overrides[search_repo] = lambda: FakeRepo(lexical=[candidate(1)])

    with TestClient(harness.app) as client:
        headers = harness.sign_in(client, "ann")
        good = client.get(
            "/v1/search", params={"q": "boiler", "from": "2026-01-01"}, headers=headers
        )
        bad = client.get("/v1/search", params={"q": "boiler", "cursor": "x"}, headers=headers)

    assert good.status_code == 200, good.text
    assert good.json()["next_cursor"] is None
    assert (bad.status_code, bad.json()["code"]) == (400, "bad_request")
