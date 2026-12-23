"""The plans of search and Ask on a real PostgreSQL 18 with VectorChord (the db tier).

The statements are the repository's own; EXPLAIN gets the SQL and parameters exactly as they would
be sent. ``MIGRATION_TEST_URL`` is a server whose role may create databases and extensions.

Provenance: ``explain`` and the database fixture follow OpenSuite's tests/db/ (commit b724b6f).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event, make_url, text
from sqlalchemy.pool import NullPool

from openpapers.repos import search
from openpapers.schemas.search import SearchFilters
from scripts.bench_search import MODEL, seed

pytestmark = [pytest.mark.db, pytest.mark.timeout(900)]

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"
SEEDED_CHUNKS = 200_000
SEEDED_DOCUMENTS = 50_000
# Common enough to matter, rare enough that the word index is the way in.
WORDS = [f"word{n}" for n in range(5000)]
GUARDED = {"chunk", "chunk_embedding", "document", "doc_reader"}


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    """A database of its own, at head and seeded once for every plan."""
    server = make_url(os.environ["MIGRATION_TEST_URL"])
    name = f"plans_search_{uuid.uuid4().hex}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    url = server.set(database=name)
    config = Config(str(ALEMBIC_INI))
    config.set_main_option(
        "sqlalchemy.url", url.render_as_string(hide_password=False).replace("%", "%%")
    )
    made = create_engine(url, poolclass=NullPool)
    try:
        command.upgrade(config, "head")
        with made.begin() as connection:
            seed(connection, chunks=SEEDED_CHUNKS, documents=SEEDED_DOCUMENTS, words=WORDS)
        yield made
    finally:
        made.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def explain(engine: Engine, statement: search.Query) -> list[dict[str, Any]]:
    """Every node of the statement's plan."""
    plans: list[Any] = []

    def capture(_c: Any, cursor: Any, sql: str, parameters: Any, _x: Any, _m: bool) -> None:
        cursor.execute("EXPLAIN (FORMAT JSON) " + sql, parameters)
        plans.append(cursor.fetchone()[0][0]["Plan"])

    with engine.connect() as connection:
        connection.execute(text("SELECT set_config('vchordrq.prefilter', 'on', true)"))
        event.listen(connection, "before_cursor_execute", capture)
        connection.execute(statement)

    nodes, waiting = [], [plans[0]]
    while waiting:
        node = waiting.pop()
        nodes.append(node)
        waiting.extend(node.get("Plans", ()))
    return nodes


def _person(engine: Engine) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text("SELECT min(id) FROM person")).scalar_one())


def _reads(nodes: list[dict[str, Any]]) -> tuple[set[str], set[str]]:
    """The large tables a plan scans whole, and the indexes it reads."""
    scanned = {n["Relation Name"] for n in nodes if n["Node Type"] == "Seq Scan"}
    return scanned & GUARDED, {n["Index Name"] for n in nodes if "Index Name" in n}


@pytest.mark.parametrize("for_ask", [False, True])
def test_q_lex_reads_the_word_index(engine: Engine, for_ask: bool) -> None:
    reading = search.Reading(_person(engine), SearchFilters(), for_ask)
    statement = search.lexical_statement(reading, "word17 word23", 200)

    scanned, used = _reads(explain(engine, statement))

    assert not scanned
    assert "ix_chunk_search" in used


@pytest.mark.parametrize("for_ask", [False, True])
def test_q_vec_reads_the_vector_index(engine: Engine, for_ask: bool) -> None:
    reading = search.Reading(_person(engine), SearchFilters(), for_ask)
    statement = search.nearest_statement(reading, [0.1] * search.EMBEDDING_DIM, MODEL, 200)

    scanned, used = _reads(explain(engine, statement))

    assert not scanned
    assert "ix_chunk_embedding_embedding" in used


def test_q_detail_reads_by_key(engine: Engine) -> None:
    pairs = [(n, n) for n in range(1, 21)]
    statement = search.details_statement(_person(engine), "word17", pairs)

    scanned, used = _reads(explain(engine, statement))

    assert not scanned
    assert "pk_chunk" in used


def test_q_facet_tags_and_q_ask_enabled_scan_no_large_table(engine: Engine) -> None:
    person = _person(engine)

    tags, _ = _reads(explain(engine, search.tags_statement(person, list(range(1, 201)))))
    asker, _ = _reads(explain(engine, search.ask_enabled_statement(person)))

    assert not tags | asker


def test_a_person_never_gets_a_chunk_outside_doc_reader(engine: Engine) -> None:
    person = _person(engine)
    with engine.connect() as connection:
        readable = set(
            connection.execute(
                text("SELECT document_id FROM doc_reader WHERE person_id = :me"), {"me": person}
            ).scalars()
        )
        reading = search.Reading(person, SearchFilters())
        for statement in (
            search.lexical_statement(reading, "word17", 200),
            search.nearest_statement(reading, [0.1] * search.EMBEDDING_DIM, MODEL, 200),
        ):
            found = [row.document_id for row in connection.execute(statement)]
            assert found
            assert set(found) <= readable
