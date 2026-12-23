"""What Ask never sends, who may not ask, and what every query is joined to."""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from ask_setup import Asking, ask
from search_fakes import FakeRepo, candidate, element
from sqlalchemy import create_engine

from openpapers.repos import Query
from openpapers.repos import search as repo_search
from openpapers.repos.search import Reading
from openpapers.schemas.ask import CitationsEvent, ErrorEvent
from openpapers.schemas.search import SearchFilters
from tests.fakes.anthropic import FakeAnthropic


def _repo(**kept_out: Any) -> FakeRepo:
    return FakeRepo(
        lexical=[candidate(1, document=1, **kept_out), candidate(2, document=2)],
        elements={1: [element("SECRET diagnosis")], 2: [element("Serviced in October.")]},
    )


@pytest.mark.parametrize("kept_out", [{"sensitive": True}, {"owner_ask_enabled": False}])
async def test_a_document_ask_may_not_send_never_reaches_the_prompt(
    tmp_path: Path, kept_out: dict[str, bool]
) -> None:
    repo = _repo(**kept_out)
    with FakeAnthropic() as fake:
        events = await ask(repo, fake.url, tmp_path)

    assert "SECRET" not in json.dumps(fake.script.requests)
    assert "Serviced in October." in json.dumps(fake.script.requests)
    assert [
        n.document.id.int for e in events if isinstance(e, CitationsEvent) for n in e.citations
    ] == [1002]
    assert (1, 1) not in repo.detail_pairs


async def test_only_sensitive_matches_is_no_results_and_no_request(tmp_path: Path) -> None:
    repo = FakeRepo(lexical=[candidate(1, sensitive=True)], elements={1: [element("SECRET")]})
    with FakeAnthropic() as fake:
        events = await ask(repo, fake.url, tmp_path)

    assert events == [ErrorEvent(code="no_results")]
    assert not fake.script.requests


async def test_a_person_with_ask_turned_off_sends_nothing(tmp_path: Path) -> None:
    with FakeAnthropic() as fake:
        events = await ask(_repo(), fake.url, tmp_path, Asking(may_ask=False))

    assert events == [ErrorEvent(code="ask_disabled")]
    assert not fake.script.requests


async def test_neither_the_question_nor_the_text_is_logged_even_at_debug(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    logging.getLogger("anthropic").setLevel(logging.NOTSET)
    with caplog.at_level(logging.DEBUG), FakeAnthropic() as fake:
        await ask(_repo(), fake.url, tmp_path, Asking(q="WHATISMYSECRET"))
        fake.script.status = 500
        await ask(_repo(), fake.url, tmp_path, Asking(q="WHATISMYSECRET"))

    assert "WHATISMYSECRET" not in caplog.text
    assert "SECRET diagnosis" not in caplog.text
    assert "October" not in caplog.text


# Only its SQL is used: nothing connects.
_DIALECT = create_engine("postgresql+psycopg://").dialect


def _sql(statement: Query) -> str:
    return str(statement.compile(dialect=_DIALECT))


def _statements(*, for_ask: bool, filters: SearchFilters | None = None) -> list[str]:
    reading = Reading(7, filters or SearchFilters(), for_ask)
    return [
        _sql(repo_search.lexical_statement(reading, "q", 200)),
        _sql(repo_search.nearest_statement(reading, [0.0], "m", 200)),
        _sql(repo_search.details_statement(7, "q", [(1, 1)], for_ask=for_ask)),
    ]


@pytest.mark.parametrize("for_ask", [False, True])
def test_every_query_of_documents_joins_the_reader_table(for_ask: bool) -> None:
    for sql in _statements(for_ask=for_ask):
        assert "JOIN doc_reader" in sql
        assert "doc_reader.person_id = " in sql
        assert "document.deleted_at IS NULL" in sql
    assert "JOIN doc_reader" in _sql(repo_search.tags_statement(7, [1]))


def test_the_candidate_queries_of_ask_exclude_inside_the_database() -> None:
    for sql in _statements(for_ask=True):
        assert "document.sensitive IS false" in sql
        assert "person.ask_enabled IS true" in sql
        assert "twin.sensitive IS true" in sql
        # A twin kept from Ask by its tag keeps the shared content back as well.
        assert "document_tag.document_id = twin.id" in sql
    for sql in _statements(for_ask=False):
        assert "person.ask_enabled IS true" not in sql


@pytest.mark.parametrize("for_ask", [False, True])
def test_every_filter_together_still_makes_a_statement(for_ask: bool) -> None:
    everything = SearchFilters(
        scope="family",
        tag="house",
        kind="pdf",
        owner=UUID(int=3),
        date_from=date(2026, 1, 1),
        date_to=date(2026, 12, 31),
        document=UUID(int=4),
    )

    for sql in _statements(for_ask=for_ask, filters=everything)[:2]:
        assert "FROM person \nWHERE person.public_id = " in sql
