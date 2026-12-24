"""Public ids for tags and rules, and the pairs of alike contents.

Revision ID: 0003_tags_rules
Revises: 0002_sources_mail
Create Date: 2026-12-23

Self-contained on purpose: the value lists are frozen with this revision. ``tag`` and ``tag_rule``
came with ``0001_initial`` without the ``public_id`` their routes name them by.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_tags_rules"
down_revision: str | None = "0002_sources_mail"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAIR_KINDS = "'duplicate', 'version', 'related'"
PAIR_STATES = "'open', 'dismissed', 'accepted'"


def _public_id() -> sa.Column[str]:
    return sa.Column("public_id", sa.Uuid, server_default=sa.text("uuidv7()"), nullable=False)


def upgrade() -> None:
    for table in ("tag", "tag_rule"):
        op.add_column(table, _public_id())
        op.create_unique_constraint(op.f(f"uq_{table}_public_id"), table, ["public_id"])
    op.create_table(
        "similar_pair",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        _public_id(),
        sa.Column("a_blob_id", sa.BigInteger, autoincrement=False, nullable=False),
        sa.Column("b_blob_id", sa.BigInteger, autoincrement=False, nullable=False),
        sa.Column("score", sa.Double, nullable=False),
        sa.Column("kind", sa.Text, nullable=False),
        sa.Column("state", sa.Text, server_default="open", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_similar_pair")),
        sa.UniqueConstraint("public_id", name=op.f("uq_similar_pair_public_id")),
        sa.UniqueConstraint(
            "a_blob_id", "b_blob_id", name=op.f("uq_similar_pair_a_blob_id_b_blob_id")
        ),
        sa.ForeignKeyConstraint(
            ["a_blob_id"],
            ["blob.id"],
            name=op.f("fk_similar_pair_a_blob_id_blob"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["b_blob_id"],
            ["blob.id"],
            name=op.f("fk_similar_pair_b_blob_id_blob"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint(f"kind IN ({PAIR_KINDS})", name=op.f("ck_similar_pair_kind")),
        sa.CheckConstraint(f"state IN ({PAIR_STATES})", name=op.f("ck_similar_pair_state")),
        sa.CheckConstraint("a_blob_id < b_blob_id", name=op.f("ck_similar_pair_ordered")),
    )
    # Q-pairs-of-blob (the other side is the unique constraint).
    op.create_index(op.f("ix_similar_pair_b_blob_id"), "similar_pair", ["b_blob_id"])
    # Q-duplicates: the open ones, newest first.
    op.create_index(
        op.f("ix_similar_pair_open"),
        "similar_pair",
        [sa.text("id DESC")],
        postgresql_where=sa.text("state = 'open'"),
    )
    # Q-near-pages: every first page's hash, compared bit by bit.
    op.create_index(
        op.f("ix_page_first_phash"),
        "page",
        ["phash", "blob_id"],
        postgresql_where=sa.text("page_no = 1 AND phash IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_page_first_phash"), table_name="page")
    op.drop_table("similar_pair")
    for table in ("tag_rule", "tag"):
        op.drop_constraint(op.f(f"uq_{table}_public_id"), table, type_="unique")
        op.drop_column(table, "public_id")
