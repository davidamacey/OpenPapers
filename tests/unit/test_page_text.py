"""The words of a few pages, and the document's facts on a search hit (for the Hearth tool)."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from search_fakes import FakeRepo, candidate
from service_setup import bearer, chunk, principal, token
from sqlalchemy import update

from openpapers.db.models import Document
from openpapers.routes.search import search_repo


class Paper:
    """Ann's document of five pages, Bob with none, and Hearth granted for both."""

    def __init__(self, harness: Harness) -> None:
        self.ann_key, self.ann = harness.person("ann")
        self.bob_key, self.bob = harness.person("bob")
        self.key, self.id = harness.document(self.ann_key, pages=5)
        chunk(harness, self.key, 0, [(1, "Boiler invoice")], kind="title")
        chunk(
            harness,
            self.key,
            1,
            [(1, "Invoice for the boiler."), (2, "Total due.")],
            heading="Boiler invoice > Amounts",
        )
        chunk(
            harness,
            self.key,
            2,
            [(2, "Pay within 30 days."), (3, "Third page.")],
            heading="Boiler invoice > Amounts",
        )
        chunk(harness, self.key, 3, [(4, "Fourth page."), (5, "Fifth page.")])
        hearth = principal(harness, "hearth", [self.ann_key, self.bob_key])
        self.token = token(harness, hearth, "hearth")
        self.url = f"/v1/documents/{self.id}/text"


@pytest.fixture
def paper(harness: Harness) -> Paper:
    return Paper(harness)


def pages(answer: Any) -> list[tuple[int, str]]:
    assert answer.status_code == 200, answer.text
    return [(item["page_no"], item["text"]) for item in answer.json()["items"]]


def test_pages_come_in_order_with_their_own_words(
    harness: Harness, paper: Paper, client: TestClient
) -> None:
    session = harness.sign_in(client, "ann")

    found = pages(client.get(f"{paper.url}?first=1&last=3", headers=session))

    # The headings once, where their section starts: chunk elements do not repeat them.
    assert found == [
        (1, "Boiler invoice\nAmounts\nInvoice for the boiler."),
        (2, "Total due.\nPay within 30 days."),
        (3, "Third page."),
    ]


def test_one_page_by_default(harness: Harness, paper: Paper, client: TestClient) -> None:
    found = pages(client.get(paper.url, headers=harness.sign_in(client, "ann")))

    assert [number for number, _ in found] == [1]


@pytest.mark.parametrize("query", ["first=1&last=4", "first=3&last=2", "first=0", "last=9"])
def test_more_than_three_pages_or_a_backward_range_is_refused(
    harness: Harness, paper: Paper, client: TestClient, query: str
) -> None:
    answer = client.get(f"{paper.url}?{query}", headers=harness.sign_in(client, "ann"))

    assert (answer.status_code, answer.json()["code"]) == (400, "bad_request")


def test_an_answer_holds_at_most_12000_characters(
    harness: Harness, client: TestClient, paper: Paper
) -> None:
    key, document = harness.document(paper.ann_key, content=b"long", pages=2)
    chunk(harness, key, 0, [(1, "a" * 9000)])
    chunk(harness, key, 1, [(2, "b" * 9000)])

    found = pages(
        client.get(
            f"/v1/documents/{document}/text?first=1&last=2",
            headers=harness.sign_in(client, "ann"),
        )
    )

    assert [len(words) for _, words in found] == [9000, 3000]


def test_text_outside_access_is_not_there(
    harness: Harness, paper: Paper, client: TestClient
) -> None:
    session = harness.sign_in(client, "bob")

    for headers in (session, bearer(paper.token, paper.bob)):
        assert client.get(paper.url, headers=headers).status_code == 404


def test_a_program_reads_the_text_of_the_person_it_names(paper: Paper, client: TestClient) -> None:
    found = pages(client.get(f"{paper.url}?first=3", headers=bearer(paper.token, paper.ann)))

    assert found == [(3, "Third page.")]


def test_a_program_gets_no_text_of_a_sensitive_document(
    harness: Harness, paper: Paper, client: TestClient
) -> None:
    with harness.engine.begin() as connection:
        connection.execute(update(Document).where(Document.id == paper.key).values(sensitive=True))

    program = client.get(paper.url, headers=bearer(paper.token, paper.ann))
    person = client.get(paper.url, headers=harness.sign_in(client, "ann"))

    assert (program.status_code, person.status_code) == (404, 200)


def test_a_search_hit_says_whose_and_of_when(
    harness: Harness, paper: Paper, client: TestClient
) -> None:
    harness.app.dependency_overrides[search_repo] = lambda: FakeRepo(
        lexical=[candidate(1, doc_date=date(2026, 3, 4))],
        elements={1: [{"text": "boiler", "page": 1, "box": [0.1, 0.1, 0.2, 0.2]}]},
    )

    answer = client.get("/v1/search?q=boiler", headers=bearer(paper.token, paper.ann))

    document = answer.json()["hits"][0]["document"]
    assert document["doc_date"] == "2026-03-04"
    assert document["owner"] == {"id": "00000000-0000-0000-0000-000000000001", "name": "Sam"}
