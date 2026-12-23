"""The household's settings: one row, today only whether the purge of the trash deletes originals.

The table starts empty and no row means off, so an upgrade changes nothing about what is kept.

Revision ID: 0005_household_setting
Revises: 0004_service_access
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_household_setting"
down_revision: str | None = "0004_service_access"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "household_setting",
        sa.Column("id", sa.SmallInteger, autoincrement=False, nullable=False),
        sa.Column("purge_originals", sa.Boolean, server_default=sa.text("false"), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_by", sa.SmallInteger, autoincrement=False, nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_household_setting")),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["person.id"],
            name=op.f("fk_household_setting_updated_by_person"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_household_setting_one_row")),
    )


def downgrade() -> None:
    op.drop_table("household_setting")
