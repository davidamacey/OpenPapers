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
    assert re.search(r"\([^()]*\) @@ websearch_to_tsquery", sql)


def test_the_ranked_scan_is_ordered_by_the_score_alone() -> None:
    # The index gives one order, the score's; a second key would sort every match instead.
    inner, outer = _lexical().split(") AS best")

    assert re.search(r"ORDER BY \([^()]*\) <@> to_bm25query\([^,]+, '\w+'\)\s+LIMIT", inner)
    assert "ORDER BY best.score, best.id, best.document_id" in outer


def test_the_ranked_scan_keeps_room_for_ties_beyond_the_limit() -> None:
    statement = search.lexical_statement(search.Reading(3, SearchFilters()), "a b", 20)
    limits = [
        value
        for name, value in statement.compile(dialect=DIALECT).params.items()
        if name.startswith("param_")
    ]

    assert sorted(limits) == [20, 20 + search.TIE_ROOM]


def test_ask_leaves_the_title_chunks_out_of_the_ranked_scan() -> None:
    inner, _ = _lexical(for_ask=True).split(") AS best")

    assert "chunk.kind !=" in inner


def test_settings_last_until_the_transaction_ends() -> None:
    statement = search.set_local(search.LEXICAL_SETTINGS)
    compiled = statement.compile(dialect=DIALECT)

    assert _sql(statement).count("set_config(") == len(search.LEXICAL_SETTINGS)
    values = list(compiled.params.values())
    assert values.count(True) == len(search.LEXICAL_SETTINGS)
    assert {"plan_cache_mode", "force_custom_plan"} <= set(values)
