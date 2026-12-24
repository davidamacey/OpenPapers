"""Folders indexed in place and e-mail in (phase 2).

Revision ID: 0002_sources_mail
Revises: 0001_initial
Create Date: 2026-12-23

Self-contained on purpose: nothing is imported from the application.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_sources_mail"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BLOB_FK = "fk_library_file_blob_id_blob"


def upgrade() -> None:
    op.add_column(
        "source", sa.Column("scan_no", sa.Integer(), server_default=sa.text("0"), nullable=False)
    )
    op.add_column("library_file", sa.Column("sha256", sa.LargeBinary()))
    op.add_column(
        "library_file",
        sa.Column("pending", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("library_file", sa.Column("missing_scan", sa.Integer()))
    op.add_column("library_file", sa.Column("error_code", sa.Text()))
    # A purged blob must not be held back by the file it came from.
    op.drop_constraint(op.f(BLOB_FK), "library_file", type_="foreignkey")
    op.create_foreign_key(
        op.f(BLOB_FK), "library_file", "blob", ["blob_id"], ["id"], ondelete="SET NULL"
    )
    # The other files with the same content, when a linked one goes.
    op.create_index(op.f("ix_library_file_sha256"), "library_file", ["sha256"])
    # Q-backfill: the files that wait to become documents, oldest first.
    op.create_index(
        op.f("ix_library_file_pending"),
        "library_file",
        ["id"],
        postgresql_where=sa.text("pending AND missing_scan IS NULL"),
    )
    op.create_table(
        "mail_account",
        sa.Column("id", sa.SmallInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("source_id", sa.SmallInteger(), nullable=False),
        sa.Column("owner_id", sa.SmallInteger(), nullable=False),
        sa.Column("host", sa.Text(), nullable=False),
        sa.Column("port", sa.Integer(), server_default=sa.text("993"), nullable=False),
        sa.Column("username", sa.Text(), nullable=False),
        sa.Column("secret_name", sa.Text(), nullable=False),
        sa.Column("folder", sa.Text(), server_default="INBOX", nullable=False),
        sa.Column("rules", postgresql.JSONB(), server_default=sa.text("'[]'"), nullable=False),
        sa.Column("last_uid", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("uid_validity", sa.BigInteger()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mail_account")),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["source.id"],
            name=op.f("fk_mail_account_source_id_source"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["person.id"], name=op.f("fk_mail_account_owner_id_person")
        ),
        sa.UniqueConstraint(
            "owner_id",
            "host",
            "username",
            "folder",
            name=op.f("uq_mail_account_owner_id_host_username_folder"),
        ),
        sa.UniqueConstraint("source_id", name=op.f("uq_mail_account_source_id")),
    )


def downgrade() -> None:
    op.drop_table("mail_account")
    op.drop_index(op.f("ix_library_file_pending"), table_name="library_file")
    op.drop_index(op.f("ix_library_file_sha256"), table_name="library_file")
    op.drop_constraint(op.f(BLOB_FK), "library_file", type_="foreignkey")
    op.create_foreign_key(op.f(BLOB_FK), "library_file", "blob", ["blob_id"], ["id"])
    for column in ("error_code", "missing_scan", "pending", "sha256"):
        op.drop_column("library_file", column)
    op.drop_column("source", "scan_no")
