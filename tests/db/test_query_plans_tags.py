"""Tags, years and pairs on PostgreSQL: the statements run, do what they say and use their indexes.

Seeded at the plan's size by ``test_query_plans_core``'s seed, with tags, chunks, first-page hashes
and pairs on top.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from test_query_plans_core import SEED, assert_served_by, explain

from openpapers.db.models import Document
from openpapers.repos import duplicates, shares, tags
from openpapers.repos.duplicates import Pair, Wanted

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

# A passage carries many words: with only "policy" and its number, the word statistics hold no
# rare word, and the planner guesses that any number is in 0.5% of the passages. The headings
# give the vocabulary of real text (5,000 words, as scripts/bench_search.py) and leave the text
# that the candidates return as it is.
# Most pairs have been decided: the open ones are a tenth, ``ix_similar_pair_open``'s rows.
MORE = """
INSERT INTO tag (name) SELECT 't' || n FROM generate_series(1, 20) n;
INSERT INTO document_tag (document_id, tag_id) SELECT id, 1 + mod(id, 20) FROM document;
INSERT INTO chunk (blob_id, recipe, ordinal, kind, page_from, page_to, heading, text, token_count)
SELECT id, 1, 0, 'text', 1, 1,
       (SELECT string_agg('word' || mod(abs(hashtextextended(id || '/' || k, 0)), 5000), ' ')
          FROM generate_series(1, 12) k),
       'policy POL-' || lpad(id::text, 7, '0'), 3
  FROM blob;
UPDATE page SET phash = hashtextextended(blob_id::text, 0) WHERE page_no = 1;
INSERT INTO similar_pair (a_blob_id, b_blob_id, score, kind, state)
SELECT id, id + 1, 0.8, 'version',
       CASE WHEN mod(id, 100) = 20 THEN 'open' WHEN mod(id, 100) < 50 THEN 'dismissed'
            ELSE 'accepted' END
  FROM blob WHERE mod(id, 10) = 0 AND id < 50000;
"""


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool)
        with made.begin() as connection:
            connection.exec_driver_sql(SEED)
            connection.exec_driver_sql(MORE)
            # The documents as a query: 50,000 ids would pass PostgreSQL's 65,535 parameters.
            for statement in shares.reader_statements(select(Document.id)):
                connection.execute(statement)
        # VACUUM as autovacuum would have by then: with no visibility map, reading a reader row
        # from its primary key looks as dear as from the heap.
        with made.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql("VACUUM ANALYZE")
        yield made
        made.dispose()


def test_the_tags_of_a_document_and_the_documents_of_a_tag(engine: Engine) -> None:
    assert_served_by(explain(engine, tags.of_document_statement(7)), "pk_document_tag")
    assert_served_by(explain(engine, tags.tagged_statement(3)), "ix_document_tag_tag_id")
    assert_served_by(explain(engine, tags.holders_statement(7)), "ix_document_current_blob_id")


def test_the_years_are_read_through_the_reader_table(engine: Engine) -> None:
    assert_served_by(explain(engine, tags.years_statement(1)), "pk_doc_reader")


def test_near_pages_and_named_numbers_use_their_indexes(engine: Engine) -> None:
    assert_served_by(
        explain(engine, duplicates.near_statement(1, 12345, 10, 25)), "ix_page_first_phash"
    )
    assert_served_by(
        explain(engine, duplicates.naming_statement(1, ["POL-0000042"], 25)), "ix_chunk_search"
    )


def test_the_pairs_are_paged_by_their_index(engine: Engine) -> None:
    assert_served_by(
        explain(engine, duplicates.list_statement(1, None, 21)), "ix_similar_pair_open"
    )


def test_candidates_come_with_hash_date_and_text(engine: Engine) -> None:
    with Session(engine) as session:
        found = duplicates.candidates(session, 1, Wanted(None, 10, ["POL-0000042"], 25))

    assert [(blob, words) for blob, _, _, words in found] == [(42, "policy POL-0000042")]


def test_a_replaced_pair_keeps_what_was_decided_and_a_tag_is_put_once(engine: Engine) -> None:
    with Session(engine) as session:
        session.execute(text("UPDATE similar_pair SET state = 'dismissed' WHERE a_blob_id = 10"))
        duplicates.replace(session, 10, [Pair(10, 11, "duplicate", 1.0)])
        duplicates.replace(session, 20, [])
        tags.tag(session, [1], 2)
        tags.tag(session, [1], 2)
        kept = session.execute(
            text("SELECT state, kind FROM similar_pair WHERE a_blob_id IN (10, 20)")
        ).all()
        tagged = session.execute(
            text("SELECT count(*) FROM document_tag WHERE document_id = 1 AND tag_id = 2")
        ).scalar_one()

    assert [tuple(row) for row in kept] == [("dismissed", "version")]
    assert tagged == 1
