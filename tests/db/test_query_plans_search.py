"""The plans of search and Ask on a real PostgreSQL 18 with VectorChord (the db tier).

The statements are the repository's own; EXPLAIN gets the SQL and parameters exactly as they would
be sent. ``MIGRATION_TEST_URL`` is a server whose role may create databases and extensions.

Provenance: ``explain`` and the database fixture follow OpenSuite's tests/db/ (commit b724b6f).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.pool import NullPool

from openpapers.db.models import EMBEDDING_DIM
from openpapers.repos import Query, search
from openpapers.schemas.search import SearchFilters
from scripts.bench_search import MODEL, seed

# Seeding 2 M chunks, their word index and their vectors takes many minutes.
pytestmark = [pytest.mark.db, pytest.mark.timeout(3600)]

# The plan's size (sections 9 and 22.1). A hosted CI runner has no room for it in memory and seeds
# fewer; the wave on the development machine checks the plans at full size.
SEEDED_CHUNKS = int(os.environ.get("OPENPAPERS_TEST_SEARCH_CHUNKS", "2000000"))
SEEDED_DOCUMENTS = 50_000
# Common enough to matter, rare enough that the word index is the way in.
WORDS = [f"word{n}" for n in range(5000)]
GUARDED = {"chunk", "chunk_embedding", "document", "doc_reader"}


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    """A database of its own, at head and seeded once for every plan."""
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool)
        with made.begin() as connection:
            seed(connection, chunks=SEEDED_CHUNKS, documents=SEEDED_DOCUMENTS, words=WORDS)
        yield made
        made.dispose()


def explain(
    engine: Engine, statement: Query, settings: dict[str, str] | None = None
) -> list[dict[str, Any]]:
    """Every node of the statement's plan, under the settings the repository runs it with."""
    plans: list[Any] = []

    def capture(_c: Any, cursor: Any, sql: str, parameters: Any, _x: Any, _m: bool) -> None:
        cursor.execute("EXPLAIN (FORMAT JSON) " + sql, parameters)
        plans.append(cursor.fetchone()[0][0]["Plan"])

    with engine.connect() as connection:
        connection.execute(search.set_local(settings or search.NEAREST_SETTINGS))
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


def _ranked_by_bm25(nodes: list[dict[str, Any]]) -> bool:
    """Whether the BM25 index itself gives the order (Block-Max WAND), not a sort of every match."""
    return any(n.get("Index Name") == "ix_chunk_bm25" and n.get("Order By") for n in nodes)


@pytest.mark.parametrize("for_ask", [False, True])
def test_q_lex_reads_the_word_index(engine: Engine, for_ask: bool) -> None:
    reading = search.Reading(_person(engine), SearchFilters(), for_ask)
    statement = search.lexical_statement(reading, "word17 word23", 200)

    nodes = explain(engine, statement, search.LEXICAL_SETTINGS)
    scanned, used = _reads(nodes)

    assert not scanned
    assert "ix_chunk_bm25" in used
    assert _ranked_by_bm25(nodes)


@pytest.mark.parametrize("for_ask", [False, True])
def test_q_lex_reads_a_common_word_by_the_word_index(engine: Engine, for_ask: bool) -> None:
    # One seeded word is in about 7 % of the chunks, as a common English word is. PostgreSQL's
    # own word index visited every match before ranking; the BM25 index ranks the top k.
    reading = search.Reading(_person(engine), SearchFilters(), for_ask)
    statement = search.lexical_statement(reading, "word17", 200)

    nodes = explain(engine, statement, search.LEXICAL_SETTINGS)
    scanned, used = _reads(nodes)

    assert not scanned
    assert "ix_chunk_bm25" in used
    assert _ranked_by_bm25(nodes)
    assert not [
        n
        for n in nodes
        if n.get("Relation Name") == "chunk" and n.get("Scan Direction") == "Backward"
    ]


@pytest.mark.parametrize("for_ask", [False, True])
def test_q_lex_exact_reads_the_word_index_for_operators(engine: Engine, for_ask: bool) -> None:
    # A phrase or a word left out needs the words' own match, which BM25 does not give; read
    # through the joins, the newest matches of a common word walked pk_chunk backward (8 to 11 s).
    reading = search.Reading(_person(engine), SearchFilters(), for_ask)
    statement = search.exact_statement(reading, '"word17 word23" -word99', 200)

    nodes = explain(engine, statement, search.EXACT_SETTINGS)
    scanned, used = _reads(nodes)

    assert not scanned
    assert "ix_chunk_search" in used
    assert not [
        n
        for n in nodes
        if n.get("Relation Name") == "chunk" and n.get("Scan Direction") == "Backward"
    ]


@pytest.mark.parametrize("for_ask", [False, True])
def test_q_vec_reads_the_vector_index(engine: Engine, for_ask: bool) -> None:
    reading = search.Reading(_person(engine), SearchFilters(), for_ask)
    statement = search.nearest_statement(reading, [0.1] * EMBEDDING_DIM, MODEL, 200)

    scanned, used = _reads(explain(engine, statement))

    assert not scanned
    assert "ix_chunk_embedding_embedding" in used


def test_q_detail_reads_by_key(engine: Engine) -> None:
    pairs = [(n, n) for n in range(1, 21)]
    statement = search.details_statement(_person(engine), "word17", pairs)

    scanned, used = _reads(explain(engine, statement))

    assert not scanned
    assert "pk_chunk" in used


def test_q_facet_tags_scans_no_large_table(engine: Engine) -> None:
    statement = search.tags_statement(_person(engine), list(range(1, 201)))

    scanned, _ = _reads(explain(engine, statement))

    assert not scanned


def test_a_person_never_gets_a_chunk_outside_doc_reader(engine: Engine) -> None:
    person = _person(engine)
    with engine.connect() as connection:
        readable = set(
            connection.execute(
                text("SELECT document_id FROM doc_reader WHERE person_id = :me"), {"me": person}
            ).scalars()
        )
        reading = search.Reading(person, SearchFilters())
        for statement, settings in (
            (search.lexical_statement(reading, "word17", 200), search.LEXICAL_SETTINGS),
            (search.exact_statement(reading, "word17 -word99", 200), search.EXACT_SETTINGS),
            (
                search.nearest_statement(reading, [0.1] * EMBEDDING_DIM, MODEL, 200),
                search.NEAREST_SETTINGS,
            ),
        ):
            connection.execute(search.set_local(settings))
            found = [row.document_id for row in connection.execute(statement)]
            assert found
            assert set(found) <= readable


def test_q_lex_fills_its_limit_when_the_person_reads_a_part_of_the_documents(
    engine: Engine,
) -> None:
    # The joins to doc_reader filter the index's best REACH_START chunks; the first person reads
    # about a third of the documents, so the first reach is enough.
    with engine.connect() as connection:
        connection.execute(search.set_local(search.LEXICAL_SETTINGS))
        reading = search.Reading(_person(engine), SearchFilters())
        rows = connection.execute(search.lexical_statement(reading, "word17", 200)).all()

    found = [(row.chunk_id, row.document_id) for row in rows]
    assert len(found) == 200
    assert len(set(found)) == 200
