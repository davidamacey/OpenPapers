"""The shape of Q-lex that the BM25 index depends on; its plan is checked in tests/db."""

from __future__ import annotations

import re

from sqlalchemy import create_engine

from openpapers.db.models import BM25_EXPRESSION, BM25_INDEX
from openpapers.repos import Query, search
from openpapers.schemas.search import SearchFilters

# Compiles only; never connects.
DIALECT = create_engine("postgresql+psycopg://").dialect


def _sql(statement: Query) -> str:
    return str(statement.compile(dialect=DIALECT))


def _bare(expression: str) -> str:
    return re.sub(r"[\s()]|chunk\.", "", expression)


def _lexical(for_ask: bool = False) -> str:
    return _sql(search.lexical_statement(search.Reading(3, SearchFilters(), for_ask), "a b", 20))


def test_the_ranked_scan_repeats_the_indexed_expression() -> None:
    # pg_textsearch matches the query to the index by the expression, so the two must not drift.
    sql = _lexical()
    scored = re.findall(r"(\([^()]*\)) <@> to_bm25query\([^,]+, '(\w+)'\)", sql)

    assert scored
    assert {(_bare(body), index) for body, index in scored} == {
        (_bare(BM25_EXPRESSION), BM25_INDEX)
    }


def _top_and_rest(sql: str) -> tuple[str, str]:
    """The subquery of the index's best-scored chunks, and the statement around it."""
    head, rest = sql.split(") AS top", 1)
    return head[head.index("FROM (SELECT") :], rest


def test_the_best_chunks_come_from_the_index_alone_in_a_limited_subquery() -> None:
    # Joined to the documents inside, the planner guessed two words' matches at a few dozen and
    # read every chunk of the readable documents (55 s at 2 M chunks). In a CTE the score was
    # computed again for every chunk instead of taken from the index (0.4 s against 9 ms).
    sql = _lexical()
    top, rest = _top_and_rest(sql)

    assert "WITH" not in sql
    assert "JOIN" not in top
    assert "FROM chunk" in top
    assert re.search(r"ORDER BY \([^()]*\) <@> to_bm25query\([^,]+, '\w+'\)\s+LIMIT", top)
    assert "JOIN doc_reader" in rest


def test_plain_words_are_ranked_by_bm25_alone() -> None:
    # Each chunk's own match costs about 0.2 ms: 18 s for two words at 2 M chunks.
    sql = _lexical()

    assert "@@" not in sql
    assert "chunk.search" not in sql


def test_the_readable_chunks_are_ordered_with_ties_by_id() -> None:
    _, rest = _top_and_rest(_lexical())

    assert "ORDER BY top.score, top.id, document.id" in rest
    assert "ORDER BY best.score, best.id, best.document_id" in rest


def test_the_index_is_asked_for_the_reach_and_the_rows_for_the_limit() -> None:
    reading = search.Reading(3, SearchFilters())
    statement = search.lexical_statement(reading, "a b", 20, reach=16_000)
    limits = [
        value
        for name, value in statement.compile(dialect=DIALECT).params.items()
        if name.startswith("param_")
    ]

    assert sorted(limits) == [20, 16_000]


def test_ask_leaves_the_title_chunks_out_of_the_ranked_scan() -> None:
    top, _ = _top_and_rest(_lexical(for_ask=True))

    assert "chunk.kind !=" in top


def test_operator_queries_take_the_word_index_behind_a_fence() -> None:
    reading = search.Reading(3, SearchFilters())
    sql = _sql(search.exact_statement(reading, '"a b" -c', 20))

    assert re.match(r"WITH matched AS MATERIALIZED\s*\(SELECT chunk\.id AS id, chunk\.blob_id", sql)
    assert "chunk.search @@ websearch_to_tsquery" in sql
    assert "<@>" not in sql


def test_web_search_operators_are_told_from_plain_words() -> None:
    assert not search.has_operators("boiler service 2024")
    assert search.has_operators('"boiler service"')
    assert search.has_operators("boiler -gas")
    assert search.has_operators("boiler OR furnace")
    assert not search.has_operators("boiler orange")


def test_the_reach_widens_while_too_few_are_readable_and_stops_at_its_bound() -> None:
    assert search.next_reach(200, 200, search.REACH_START, -1) is None
    assert search.next_reach(57, 200, 2_000, -1) == 16_000
    assert search.next_reach(0, 200, 2_000, -1) == 16_000
    assert search.next_reach(90, 200, 16_000, 57) == search.REACH_MAX
    assert search.next_reach(150, 200, search.REACH_MAX, 90) is None


def test_the_reach_stops_when_widening_found_nothing_more() -> None:
    assert search.next_reach(57, 200, 16_000, 57) is None


def test_settings_last_until_the_transaction_ends() -> None:
    statement = search.set_local(search.LEXICAL_SETTINGS)
    compiled = statement.compile(dialect=DIALECT)

    assert _sql(statement).count("set_config(") == len(search.LEXICAL_SETTINGS)
    values = list(compiled.params.values())
    assert values.count(True) == len(search.LEXICAL_SETTINGS)
    assert {"plan_cache_mode", "force_custom_plan"} <= set(values)
