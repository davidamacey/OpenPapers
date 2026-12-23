"""The queries of service tokens, the gate, the household feed and page text use their indexes
(the db tier). Seeded at the plan's size for documents, and large enough elsewhere that the planner
has a choice.
"""

from __future__ import annotations

import datetime
import hashlib
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.pool import NullPool
from test_query_plans_core import assert_served_by, explain, one

from openpapers.db.models import Document
from openpapers.repos import documents, pages, people, service, shares, suite

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

DOCUMENTS = 50_000

SEED = f"""
INSERT INTO person (subject, display_name, email, role)
SELECT 'local:p' || n, 'p' || n, 'p' || n || '@example.test', 'member'
  FROM generate_series(1, 5000) n;
INSERT INTO team_member (team_id, person_id) SELECT 1, id FROM person WHERE id <= 8;
INSERT INTO service_principal (name) SELECT 's' || n FROM generate_series(1, 2000) n;
INSERT INTO service_token (principal_id, token_sha256, scopes, expires_at)
SELECT 1 + mod(n, 2000), sha256(n::text::bytea), ARRAY['suite:feed'], now() + interval '1 day'
  FROM generate_series(1, 20000) n;
INSERT INTO service_grant (principal_id, person_id)
SELECT s.id, 1 + mod((s.id + n), 5000) FROM service_principal s, generate_series(1, 4) n;
INSERT INTO blob (sha256, size_bytes, state)
SELECT sha256(n::text::bytea), 1000, 'ready' FROM generate_series(1, {DOCUMENTS}) n;
INSERT INTO document (owner_id, source_id, title, current_blob_id, visibility, updated_at)
SELECT 1 + mod(b.id, 8), 1, 'd' || b.id, b.id,
       CASE WHEN mod(b.id, 4) = 0 THEN 'family' ELSE 'private' END,
       -- Ten documents share each moment: the keyset has ties to break.
       now() - ((b.id / 10) || ' minutes')::interval
  FROM blob b;
INSERT INTO page (blob_id, page_no, width_pt, height_pt)
SELECT b.id, n, 595, 842 FROM blob b, generate_series(1, 3) n;
INSERT INTO chunk (blob_id, recipe, ordinal, kind, page_from, page_to, text, token_count)
SELECT b.id, 1, n, 'text', 1 + n / 2, 1 + n / 2, 'words', 1
  FROM blob b, generate_series(0, 5) n;
"""


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool)
        with made.begin() as connection:
            connection.exec_driver_sql(SEED)
            # The documents as a query: 50,000 ids would pass PostgreSQL's 65,535 parameters.
            for statement in shares.reader_statements(select(Document.id)):
                connection.execute(statement)
        with made.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql("ANALYZE")
        yield made
        made.dispose()


def an_id(engine: Engine, sql: str) -> uuid.UUID:
    return uuid.UUID(str(one(engine, sql)))


def recently() -> datetime.datetime:
    return datetime.datetime.now(datetime.UTC) - datetime.timedelta(hours=1)


@pytest.mark.parametrize(
    ("statement", "index"),
    [
        (
            service.token_statement(hashlib.sha256(b"100").digest()),
            "uq_service_token_token_sha256",
        ),
        (service.people_statement(100, 100), "pk_service_grant"),
        (people.by_email_statement("P100@example.test"), "ix_person_email_lower"),
        (pages.words_statement(100, 1, range(1, 4), 500), "uq_chunk_blob_id_recipe_ordinal"),
        (suite.passages_statement(100, 1, 3000), "uq_chunk_blob_id_recipe_ordinal"),
    ],
)
def test_a_lookup_uses_its_index(engine: Engine, statement: Any, index: str) -> None:
    assert_served_by(explain(engine, statement), index)


def test_a_granted_person_is_found_by_both_keys(engine: Engine) -> None:
    person = an_id(engine, "SELECT public_id FROM person WHERE id = 102")

    nodes = explain(engine, service.granted_statement(100, person))

    assert_served_by(nodes, "uq_person_public_id", "pk_service_grant")


@pytest.mark.parametrize("statement", [suite.changes_statement, suite.removed_statement])
def test_a_page_of_the_feed_walks_the_order_of_changes(engine: Engine, statement: Any) -> None:
    last = suite.After(recently(), an_id(engine, "SELECT public_id FROM document WHERE id = 600"))

    # No ``since`` is a first sync: the whole feed in order, still a page at a time.
    for since, after in ((recently(), None), (recently(), last), (None, None), (None, last)):
        nodes = explain(engine, statement(since, after, 101))
        assert_served_by(nodes, "ix_document_updated_at_id")


def test_the_feed_pages_across_equal_times_without_loss(engine: Engine) -> None:
    since = recently()
    with engine.connect() as connection:
        everything = connection.execute(suite.changes_statement(since, None, 1000)).all()
        found: list[uuid.UUID] = []
        after = None
        while page := connection.execute(suite.changes_statement(since, after, 7)).all():
            found += [row.public_id for row in page]
            after = suite.After(page[-1].updated_at, page[-1].public_id)

    assert found == [row.public_id for row in everything]
    assert len(found) > 7


def test_one_document_of_the_feed_and_one_for_a_program(engine: Engine) -> None:
    public_id = an_id(engine, "SELECT public_id FROM document WHERE id = 8")

    for statement in (
        suite.asset_statement(public_id),
        documents.content_statement(1, public_id, outward=True),
    ):
        assert_served_by(explain(engine, statement), "uq_document_public_id")
