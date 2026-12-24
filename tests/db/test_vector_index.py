"""The vector index is rebuilt for its rows and search keeps an index (the db tier)."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pg_database import migrated_database
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from openpapers.repos import vector_index

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

SEED = (
    "INSERT INTO blob (sha256, size_bytes) VALUES (sha256('v'::bytea), 1)",
    "INSERT INTO embed_model (name, revision, dim) VALUES ('m', '1', 384)",
    "INSERT INTO chunk (blob_id, recipe, ordinal, kind, page_from, page_to, text, token_count) "
    "SELECT 1, 1, n, 'text', 1, 1, 't', 1 FROM generate_series(1, 2000) n",
    "INSERT INTO chunk_embedding (chunk_id, model_id, embedding) "
    "SELECT c.id, 1, (SELECT array_agg(random()) FROM generate_series(1, 384) "
    "WHERE c.id IS NOT NULL)::vector "
    "FROM chunk c",
)


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    with migrated_database() as made:
        yield made


async def test_the_index_is_built_with_lists_once_the_rows_want_them(url: str) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    sizing = vector_index.Sizing(min_rows=1000, rows_per_list=500, build_threads=1)
    try:
        async with engine.begin() as connection:
            for statement in SEED:
                await connection.exec_driver_sql(statement)

        first = await vector_index.resize(engine, sizing)
        second = await vector_index.resize(engine, sizing)

        assert (first.outcome, first.lists, first.wanted) == ("rebuilt", 0, 4)
        assert (second.outcome, second.lists) == ("fits", 4)
        async with engine.connect() as connection:
            options = await connection.exec_driver_sql(
                "SELECT reloptions FROM pg_class WHERE relname = 'ix_chunk_embedding_embedding'"
            )
            stored = options.scalar_one()
        assert "probes=1" in stored
        assert "epsilon=1.4" in stored
    finally:
        await engine.dispose()
