"""The pipeline's queries use their indexes at the planned size (the db tier).

Seeded at the plan's size, 50 000 documents (plan section 9), with little left to do: the partial
indexes exist for exactly that shape. ``explain`` and the database helper are the core tests'.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterator
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool
from test_query_plans_core import assert_served_by, explain

from openpapers.pipeline.planner import MAX_ATTEMPTS, TIME_LIMITS
from openpapers.pipeline.rows import AttachmentBlob, Outcome, PageRow
from openpapers.repos import blobs, chunks, processing

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

DOCUMENTS = 50_000
LARGE = {"processing_run", "chunk", "chunk_embedding"}
RUN_INDEX = "uq_processing_run_blob_id_stage"
STATUS_INDEX = "ix_processing_run_state_stage"

SEED = f"""
INSERT INTO person (subject, display_name, role)
SELECT 'local:p' || n, 'p' || n, 'member' FROM generate_series(1, 8) n;
INSERT INTO blob (sha256, size_bytes, state)
SELECT sha256(n::text::bytea), 1000,
       CASE WHEN mod(n, 1000) = 0 THEN 'new' WHEN mod(n, 1001) = 0 THEN 'failed' ELSE 'ready' END
  FROM generate_series(1, {DOCUMENTS}) n;
INSERT INTO document (owner_id, source_id, title, current_blob_id, visibility)
SELECT 1 + mod(b.id, 8), 1, 'd' || b.id, b.id, 'private' FROM blob b;
INSERT INTO doc_reader (person_id, document_id) SELECT owner_id, id FROM document;
INSERT INTO page (blob_id, page_no, width_pt, height_pt)
SELECT b.id, n, 595, 842 FROM blob b, generate_series(1, 5) n;
INSERT INTO chunk (blob_id, recipe, ordinal, kind, page_from, page_to, text, token_count,
                   needs_embedding)
SELECT b.id, 1, n, 'text', 1, 1, 'synthetic', 1, mod(b.id, 1000) = 0
  FROM blob b, generate_series(0, 3) n;
INSERT INTO embed_model (name, revision, dim) VALUES ('seeded', 'r', 384);
INSERT INTO processing_run (blob_id, stage, state, attempts, started_at)
SELECT b.id, s.stage,
       CASE WHEN mod(b.id, 500) <> 0 THEN 'done'
            WHEN s.stage = 'ocr' THEN 'failed'
            WHEN s.stage = 'layout' THEN 'running'
            ELSE 'queued' END,
       1, now() - interval '2 days'
  FROM blob b,
       unnest(ARRAY['store', 'analyze', 'convert', 'ocr', 'layout', 'chunk']) AS s(stage);
"""


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool)
        with made.begin() as connection:
            connection.exec_driver_sql(SEED)
        with made.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql("ANALYZE")
        yield made
        made.dispose()


class Answer:
    """What a recorded statement answers: enough for the function to go on."""

    def __init__(self, sql: str) -> None:
        # One parent document that matches no row, so that the later statements are reached.
        parents = sql.startswith("INSERT INTO document (")
        self._rows = [SimpleNamespace(id=10_000_000)] if parents else []

    def __iter__(self) -> Iterator[Any]:
        return iter(self._rows)

    def first(self) -> None:
        return None

    def scalar_one(self) -> int:
        return 1


class Recorder:
    """A ``Session`` that keeps a repository function's statements instead of running them."""

    def __init__(self) -> None:
        self.statements: list[Any] = []

    def execute(self, statement: Any, parameters: Any = None) -> Answer:
        self.statements.append(statement)
        return Answer(str(statement))

    def scalars(self, statement: Any) -> Answer:
        return self.execute(statement)


def nodes_of(engine: Engine, work: Callable[[Session], object]) -> list[dict[str, Any]]:
    """Every plan node of every statement ``work`` sends."""
    recorder = Recorder()
    work(cast("Session", recorder))
    return [node for statement in recorder.statements for node in explain(engine, statement)]


def assert_index_only(nodes: list[dict[str, Any]], *indexes: str) -> None:
    """One of ``indexes`` serves it, and no large table of the pipeline's is read whole."""
    assert_served_by(nodes, *indexes)
    scanned = {n["Relation Name"] for n in nodes if n["Node Type"].endswith("Seq Scan")}
    assert not scanned & LARGE, f"sequential scan of {scanned & LARGE}"


@pytest.mark.parametrize(
    ("statement", "index"),
    [
        (blobs.get_statement(100), "pk_blob"),
        (blobs.get_statement(hashlib.sha256(b"100").digest()), "uq_blob_sha256"),
        (blobs.pending_statement(MAX_ATTEMPTS, 500), "ix_blob_pending"),
        (blobs.pages_statement(100), "uq_page_blob_id_page_no"),
        (blobs.depth_statement(100, 3), "ix_document_current_blob_id"),
        (processing.stale_statement(TIME_LIMITS, 500), STATUS_INDEX),
        (processing.open_counts_statement(), STATUS_INDEX),
        (processing.failure_counts_statement(), STATUS_INDEX),
    ],
)
def test_a_read_uses_its_index(engine: Engine, statement: Any, index: str) -> None:
    assert_index_only(explain(engine, statement), index)


def test_the_uploads_of_the_last_minutes_are_found_by_an_index(engine: Engine) -> None:
    # The seeded documents were all just added: the worst case, a large batch.
    nodes = explain(engine, blobs.recent_uploads_statement(timedelta(minutes=10)))

    assert_served_by(nodes, "ix_document_added_at_id")
    assert "Seq Scan" not in {n["Node Type"] for n in nodes if n.get("Relation Name") == "document"}


def test_chunks_that_wait_for_a_vector_are_found_by_an_index(engine: Engine) -> None:
    assert_index_only(
        explain(engine, chunks.pending_statement(1000, 256)),
        "ix_chunk_needs_embedding",
        "uq_chunk_blob_id_recipe_ordinal",
    )


@pytest.mark.parametrize(
    ("work", "index"),
    [
        (
            lambda s: blobs.set_content(s, 100, mime="application/pdf", kind="pdf", size=1),
            "pk_blob",
        ),
        (lambda s: blobs.set_state(s, 100, "processing"), "pk_blob"),
        (
            lambda s: blobs.replace_pages(s, 100, [PageRow(1, 595, 842, 0, "pdf", "not_needed")]),
            "uq_page_blob_id_page_no",
        ),
        (lambda s: blobs.touch_documents(s, 100), "ix_document_current_blob_id"),
        (
            lambda s: blobs.link_attachment(
                s, 100, AttachmentBlob(bytes(32), 1, "application/pdf", "pdf", "a.pdf")
            ),
            "ix_doc_reader_document_id",
        ),
        (lambda s: chunks.replace(s, 100, 1, []), "uq_chunk_blob_id_recipe_ordinal"),
        (
            lambda s: chunks.save_vectors(
                s, model="seeded", revision="r", dim=384, vectors=[(1, [0.1] * 384)]
            ),
            "pk_chunk",
        ),
        (lambda s: processing.reset(s, 100, ["ocr"]), RUN_INDEX),
        (lambda s: processing.postpone(s, 500, "layout"), RUN_INDEX),
        (lambda s: processing.revive(s, 500, MAX_ATTEMPTS, TIME_LIMITS), RUN_INDEX),
    ],
)
def test_a_write_finds_its_rows_by_an_index(
    engine: Engine, work: Callable[[Session], object], index: str
) -> None:
    assert_index_only(nodes_of(engine, work), index)


@pytest.mark.parametrize(
    "work",
    [
        lambda s: processing.claim(s, 100, "ocr", TIME_LIMITS["ocr"]),
        lambda s: processing.finish(s, 100, "ocr", Outcome("done")),
        lambda s: processing.skip(s, 100, ["ocr"]),
    ],
)
def test_a_run_is_upserted_on_its_unique_index(
    engine: Engine, work: Callable[[Session], object]
) -> None:
    [top] = [n for n in nodes_of(engine, work) if n["Node Type"] == "ModifyTable"]

    assert top["Conflict Arbiter Indexes"] == [RUN_INDEX]
