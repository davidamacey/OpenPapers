"""The core queries use their indexes at the planned size (the db tier).

The statements are the repositories' own; EXPLAIN gets the SQL and parameters exactly as they
would be sent. Seeded at the plan's size: 50 000 documents (plan section 9).

Provenance: ``explain`` adapted from OpenSuite's tests/db/test_query_plans.py (commit b724b6f).
"""

from __future__ import annotations

import datetime
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine, event, select, text
from sqlalchemy.pool import NullPool

from openpapers.db.models import Document
from openpapers.repos import audit, documents, links, pages, people, shares, trash
from openpapers.repos.documents import After, ListFilter

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

DOCUMENTS = 50_000
# The tables that grow with the library. ``share`` is not one: a share is made by hand, one at a
# time; at the 5,000 seeded here (10% of documents, 14% of them one person's) reading it whole is
# the planner's cheapest plan, and its indexes are only worth it when a person holds few shares.
LARGE = {"document", "doc_reader", "blob", "document_version", "page", "share_link"}

SEED = f"""
INSERT INTO person (subject, display_name, role)
SELECT 'local:p' || n, 'p' || n, 'member' FROM generate_series(1, 8) n;
INSERT INTO team_member (team_id, person_id) SELECT 1, id FROM person;
INSERT INTO blob (sha256, size_bytes, state)
SELECT sha256(n::text::bytea), 1000, 'ready' FROM generate_series(1, {DOCUMENTS}) n;
INSERT INTO document (owner_id, source_id, title, current_blob_id, visibility, doc_date, added_at)
SELECT CASE WHEN mod(b.id, 1000) = 0 THEN 8 ELSE 1 + mod(b.id, 7) END, 1, 'd' || b.id, b.id,
       CASE WHEN mod(b.id, 4) = 0 THEN 'family' ELSE 'private' END,
       CASE WHEN mod(b.id, 3) = 0 THEN NULL ELSE DATE '2020-01-01' + (mod(b.id, 2000))::int END,
       now() - (b.id || ' minutes')::interval
  FROM blob b;
INSERT INTO document_version (document_id, blob_id, version_no, filename, created_by)
SELECT id, current_blob_id, 1, 'd.pdf', owner_id FROM document;
INSERT INTO page (blob_id, page_no, width_pt, height_pt)
SELECT b.id, n, 595, 842 FROM blob b, generate_series(1, 5) n;
INSERT INTO share (document_id, person_id, permission)
SELECT id, 1 + mod(owner_id, 8), 'view' FROM document WHERE mod(id, 10) = 0;
INSERT INTO share_link (document_id, token_sha256, expires_at, created_by)
SELECT id, sha256(id::text::bytea), now() + interval '7 days', owner_id
  FROM document WHERE mod(id, 5) = 0;
"""


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool)
        with made.begin() as connection:
            connection.exec_driver_sql(SEED)
            # As recompute_readers does: the documents as a query, not 50,000 bound parameters.
            for statement in shares.reader_statements(select(Document.id)):
                connection.execute(statement)
        with made.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql("ANALYZE")
        yield made
        made.dispose()


def explain(engine: Engine, statement: Any) -> list[dict[str, Any]]:
    """Every node of the statement's plan."""
    plans: list[Any] = []

    def capture(_c: Any, cursor: Any, sql: str, parameters: Any, _x: Any, _m: bool) -> None:
        cursor.execute("EXPLAIN (FORMAT JSON) " + sql, parameters)
        plans.append(cursor.fetchone()[0][0]["Plan"])

    with engine.connect() as connection:
        event.listen(connection, "before_cursor_execute", capture)
        connection.execute(statement)
        connection.rollback()

    nodes, waiting = [], [plans[0]]
    while waiting:
        node = waiting.pop()
        nodes.append(node)
        waiting.extend(node.get("Plans", ()))
    return nodes


def assert_served_by(nodes: list[dict[str, Any]], *indexes: str) -> None:
    used = {node.get("Index Name") for node in nodes}
    scanned = {n["Relation Name"] for n in nodes if n["Node Type"].endswith("Seq Scan")}
    assert used & set(indexes), f"none of {indexes} is used; indexes in the plan: {used}"
    assert not scanned & LARGE, f"sequential scan of {scanned & LARGE}"


def one(engine: Engine, sql: str) -> Any:
    with engine.connect() as connection:
        return connection.execute(text(sql)).scalar_one()


# Person 8 owns 50 of the 50,000 documents (a child's few): walking every newest document to find
# theirs would read the table, so their own list must come from the owner index.
@pytest.mark.parametrize(
    ("person", "wanted", "index"),
    [
        (8, ListFilter(scope="mine"), "ix_document_owner_id_added_at_id"),
        (1, ListFilter(), "ix_document_added_at_id"),
        (1, ListFilter(sort="date"), "ix_document_date_sort"),
    ],
)
def test_a_page_of_the_library_walks_its_order(
    engine: Engine, person: int, wanted: ListFilter, index: str
) -> None:
    last = uuid.UUID(str(one(engine, "SELECT public_id FROM document WHERE id = 100")))
    value = (
        datetime.date(2022, 1, 1) if wanted.sort == "date" else datetime.datetime.now(datetime.UTC)
    )

    for after in (None, After(value, last)):
        assert_served_by(
            explain(engine, documents.list_statement(person, wanted, after, 21)), index
        )


def test_one_document_is_found_by_its_public_id(engine: Engine) -> None:
    public_id = uuid.UUID(str(one(engine, "SELECT public_id FROM document WHERE id = 8")))

    nodes = explain(engine, documents.one_statement(1, public_id))

    assert_served_by(nodes, "uq_document_public_id")
    assert_served_by(nodes, "pk_doc_reader", "ix_doc_reader_document_id")


@pytest.mark.parametrize(
    ("statement", "index"),
    [
        (documents.versions_statement(100, None, 21), "uq_document_version_document_id_version_no"),
        (documents.filename_statement(100, 100), "uq_document_version_document_id_version_no"),
        (documents.held_statement(1, 100), "ix_document_current_blob_id"),
        (documents.attachments_statement(1, 100, 200), "ix_document_parent_id"),
        (documents.blob_statement(b"x" * 32), "uq_blob_sha256"),
        (pages.list_statement(100, 0, 100), "uq_page_blob_id_page_no"),
        (pages.one_statement(100, 2), "uq_page_blob_id_page_no"),
        (shares.list_statement(100), "uq_share_document_id_person_id_team_id"),
        (links.revoke_statement(100), "ix_share_link_document_id"),
        (links.expire_statement(datetime.datetime.now(datetime.UTC)), "ix_share_link_expires_at"),
        (shares.reader_statements([100])[0], "ix_doc_reader_document_id"),
    ],
)
def test_a_lookup_uses_its_index(engine: Engine, statement: Any, index: str) -> None:
    assert_served_by(explain(engine, statement), index)


def test_the_audit_is_pruned_from_its_oldest_end(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO audit_event (at, action) "
            "SELECT now() - (n || ' minutes')::interval, 'view' "
            "FROM generate_series(1, 200000) n"
        )
        connection.exec_driver_sql("ANALYZE audit_event")
    before = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=100)

    assert_served_by(explain(engine, audit.prune_statement(before, 1000)), "ix_audit_event_at")


def test_the_people_queries_read_only_the_household(engine: Engine) -> None:
    for statement in (people.by_subject_statement("local:p1"), people.active_statement()):
        nodes = explain(engine, statement)

        assert {n.get("Relation Name") for n in nodes} - {None} == {"person"}


def test_what_is_shared_with_a_person_is_found_through_the_shares(engine: Engine) -> None:
    shared = uuid.UUID(str(one(engine, "SELECT public_id FROM document WHERE id = 10")))
    for statement in (
        documents.list_statement(2, ListFilter(scope="shared"), None, 21),
        documents.one_statement(2, shared),
    ):
        nodes = explain(engine, statement)

        # What a person is shared reaches them through the reader table, never a whole document
        # table; the shares themselves are read whole (see LARGE).
        assert_served_by(nodes, "pk_doc_reader")
        assert "share" in {n.get("Relation Name") for n in nodes}


def test_a_link_is_found_and_listed_by_its_indexes(engine: Engine) -> None:
    now = datetime.datetime.now(datetime.UTC)
    public_id = uuid.UUID(str(one(engine, "SELECT public_id FROM share_link LIMIT 1")))
    token = bytes(one(engine, "SELECT token_sha256 FROM share_link LIMIT 1"))
    after = links.After(now, public_id)

    for statement, index in (
        (links.live_statement(token, now), "uq_share_link_token_sha256"),
        (links.use_statement(1, now), "pk_share_link"),
        (links.mine_statement(2, now, None, 21), "ix_share_link_created_by_created_at"),
        (links.mine_statement(2, now, after, 21), "ix_share_link_created_by_created_at"),
        (links.one_statement(2, public_id), "uq_share_link_public_id"),
    ):
        assert_served_by(explain(engine, statement), index)


def test_the_purge_finds_old_trash_and_unused_content_by_their_indexes(engine: Engine) -> None:
    before = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=30)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE document SET deleted_at = now() - interval '40 days' WHERE mod(id, 500) = 0"
        )
        connection.exec_driver_sql("ANALYZE document")

    assert_served_by(explain(engine, trash.due_statement(before, 200)), "ix_document_deleted_at")
    for statement, index in (
        (trash.left_behind_statement([100]), "ix_document_parent_id"),
        (trash.blobs_statement([100]), "pk_blob"),
        (trash.unused_blobs_statement([100]), "pk_blob"),
    ):
        assert_served_by(explain(engine, statement), index)


def test_the_purge_of_originals_claims_contents_by_their_hash(engine: Engine) -> None:
    held = bytes(one(engine, "SELECT sha256 FROM blob LIMIT 1"))

    nodes = explain(engine, trash.claim_statement([held, b"n" * 32]))

    arbiters = {name for node in nodes for name in node.get("Conflict Arbiter Indexes", [])}
    assert arbiters == {"uq_blob_sha256"}


def test_a_documents_activity_is_read_by_its_index(engine: Engine) -> None:
    now = datetime.datetime.now(datetime.UTC)
    for before in (None, now):
        assert_served_by(
            explain(engine, audit.history_statement(100, before, 21)),
            "ix_audit_event_document_id_at",
        )
