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


def test_a_share_of_an_email_reaches_the_attachments_below_it(connection: Connection) -> None:
    for child_of in ("parent_id IS NULL", "parent_id IS NOT NULL"):
        connection.exec_driver_sql(
            "INSERT INTO document (owner_id, source_id, title, current_blob_id, parent_id) "
            f"SELECT owner_id, source_id, title, current_blob_id, id FROM document WHERE {child_of}"
        )
    connection.exec_driver_sql(
        "INSERT INTO share (document_id, person_id, permission) SELECT d.id, p.id, 'view' "
        "FROM document d, person p WHERE p.display_name = 'guest' AND d.parent_id IS NULL"
    )
    ids = list(connection.execute(text("SELECT id FROM document")).scalars())

    for statement in shares.reader_statements(ids):
        connection.execute(statement)

    reached = connection.execute(
        text(
            "SELECT count(*) FROM doc_reader r JOIN person p ON p.id = r.person_id "
            "WHERE p.display_name = 'guest'"
        )
    )
    assert (len(ids), reached.scalar_one()) == (3, 3)


def test_a_new_team_member_is_found_by_the_documents_opened_to_a_team(
    connection: Connection,
) -> None:
    connection.execute(
        text(
            "INSERT INTO share (document_id, team_id, permission) SELECT d.id, t.id, 'view' "
            "FROM document d, team t WHERE t.key = 'kids'"
        )
    )
    connection.execute(text("UPDATE document SET visibility = 'private'"))

    found = list(connection.execute(shares.opened_to_a_team()).scalars())

    assert found == list(connection.execute(text("SELECT id FROM document")).scalars())
