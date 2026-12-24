"""Q-lex ranks by BM25: pg_textsearch and its index on what a chunk says.

PostgreSQL's own word search visits every match of a word before it ranks: a word in 19 % of 2 M
chunks took seconds. pg_textsearch 1.6.1 ranks the top k with Block-Max WAND, skipping blocks that
cannot make the cut (https://github.com/timescale/pg_textsearch/blob/v1.6.1/README.md, "Query
Performance"). Its library must be preloaded (``shared_preload_libraries``, set by the compose
files and the image's sample configuration).

The index holds heading and text as one field, the README's multi-column expression index; BM25
has no field weights. ``ix_chunk_search`` stays: Q-dup-naming (repos/duplicates.py) reads it.

A plain ``CREATE INDEX``: the upgrade runs before the API serves (the ``migrate`` service), so no
write waits on it.

Revision ID: 0006_chunk_bm25
Revises: 0005_household_setting
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_chunk_bm25"
down_revision: str | None = "0005_household_setting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Frozen here; the models' BM25_EXPRESSION is the same text.
BM25_EXPRESSION = "(heading || ' ') || text"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_textsearch")
    # Q-lex.
    op.create_index(
        op.f("ix_chunk_bm25"),
        "chunk",
        # An expression in an index's column list stands in its own parentheses.
        [sa.text(f"({BM25_EXPRESSION})")],
        postgresql_using="bm25",
        postgresql_with={"text_config": "english"},
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_chunk_bm25"), table_name="chunk")
    op.execute("DROP EXTENSION IF EXISTS pg_textsearch")
