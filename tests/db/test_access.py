"""``doc_reader`` on PostgreSQL, through the repository's recompute (the db tier)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pg_database import migrated_database
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.pool import NullPool

from openpapers.repos import shares

pytestmark = pytest.mark.db

SEED = """
INSERT INTO person (subject, display_name, role)
VALUES ('local:ann', 'ann', 'member'), ('local:bob', 'bob', 'member'),
       ('local:kim', 'kim', 'child'), ('local:guest', 'guest', 'member');
INSERT INTO team_member (team_id, person_id)
SELECT t.id, p.id FROM person p JOIN team t
  ON t.key = CASE p.display_name WHEN 'kim' THEN 'kids' ELSE 'family' END
 WHERE p.display_name <> 'guest';
INSERT INTO blob (sha256, size_bytes) VALUES ('\\x01', 1);
INSERT INTO document (owner_id, source_id, title, current_blob_id)
SELECT p.id, s.id, 't', b.id FROM person p, source s, blob b WHERE p.display_name = 'ann';
"""


@pytest.fixture
def connection() -> Iterator[Connection]:
    with migrated_database() as url:
        engine = create_engine(url, poolclass=NullPool)
        with engine.begin() as made:
            made.exec_driver_sql(SEED)
            yield made
        engine.dispose()


def readers_after(connection: Connection, visibility: str) -> set[str]:
    connection.execute(text("UPDATE document SET visibility = :v"), {"v": visibility})
    ids = list(connection.execute(text("SELECT id FROM document")).scalars())
    connection.execute(shares.lock_statement(ids))
    for statement in shares.reader_statements(ids):
        connection.execute(statement)
    found = connection.execute(
        text("SELECT p.display_name FROM doc_reader r JOIN person p ON p.id = r.person_id")
    )
    return set(found.scalars())


def test_readers_follow_family_household_private(connection: Connection) -> None:
    assert readers_after(connection, "family") == {"ann", "bob"}
    assert readers_after(connection, "household") == {"ann", "bob", "kim"}
    assert readers_after(connection, "private") == {"ann"}


def test_shares_add_to_private(connection: Connection) -> None:
    connection.execute(
        text(
            "INSERT INTO share (document_id, person_id, permission) SELECT d.id, p.id, 'view' "
            "FROM document d, person p WHERE p.display_name = 'guest'"
        )
    )
    connection.execute(
        text(
            "INSERT INTO share (document_id, team_id, permission) SELECT d.id, t.id, 'view' "
            "FROM document d, team t WHERE t.key = 'kids'"
        )
    )

    assert readers_after(connection, "private") == {"ann", "guest", "kim"}
