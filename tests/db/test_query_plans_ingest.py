"""The folder scan's and backfill's queries use their indexes at the planned size (the db tier):
300 000 library files (plan 11.4)."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from typing import Any

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import NullPool
from test_query_plans_core import explain

from openpapers.repos import sources, trash

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

SEED = """
INSERT INTO source (kind, name, root) VALUES ('library', 'Docs', '/libraries/docs');
INSERT INTO library_file (source_id, rel_path, size_bytes, mtime, sha256, pending)
SELECT 2, 'f/' || lpad(n::text, 7, '0') || '.pdf', 1000, now(), sha256(n::text::bytea),
       mod(n, 1000) = 0
  FROM generate_series(1, 300000) n;
ANALYZE;
"""
# As many contents as one batch of the purge asks about.
PURGED = [hashlib.sha256(str(n).encode()).digest() for n in range(1, 201)]


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool, isolation_level="AUTOCOMMIT")
        with made.connect() as connection:
            for statement in SEED.split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)
        yield made
        made.dispose()


@pytest.mark.parametrize(
    ("statement", "index"),
    [
        (
            sources.manifest_statement(2, "f/0150000.pdf", 5000),
            "uq_library_file_source_id_rel_path",
        ),
        (
            sources.files_statement(2, ["f/0000001.pdf", "f/0200000.pdf"]),
            "uq_library_file_source_id_rel_path",
        ),
        (sources.pending_statement(10), "ix_library_file_pending"),
        (sources.same_content_statement(b"x" * 32, 1), "ix_library_file_sha256"),
        (sources.other_files_statement(1, 1), "ix_library_file_document_id"),
        (trash.library_holds_statement(PURGED), "ix_library_file_sha256"),
    ],
)
def test_a_library_query_uses_its_index(engine: Engine, statement: Any, index: str) -> None:
    nodes = explain(engine, statement)

    assert index in {node.get("Index Name") for node in nodes}
    assert not any(
        node["Node Type"] == "Seq Scan" and node.get("Relation Name") == "library_file"
        for node in nodes
    )
