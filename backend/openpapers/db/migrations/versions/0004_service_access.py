"""Service access and the gate: what the routes need on top of 0001's tables.

A principal gets a public id (who-am-I names it), a token its creation time (the list shows it),
the audit log the actions of service access, and an e-mail an index for the gate's adoption.

Revision ID: 0004_service_access
Revises: 0003_tags_rules
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_service_access"
down_revision: str | None = "0003_tags_rules"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BEFORE = (
    "view",
    "download",
    "share",
    "unshare",
    "link_create",
    "link_open",
    "link_revoke",
    "delete",
    "restore",
    "ask_cited",
)
_ADDED = (
    "principal_create",
    "token_create",
    "token_rotate",
    "token_revoke",
    "grant_add",
    "grant_remove",
    "service_refused",
)


def _actions(allowed: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{action}'" for action in allowed)
    op.drop_constraint(op.f("ck_audit_event_action"), "audit_event", type_="check")
    op.create_check_constraint(
        op.f("ck_audit_event_action"), "audit_event", f"action IN ({listed})"
    )


def upgrade() -> None:
    op.add_column(
        "service_principal",
        sa.Column(
            "public_id",
            postgresql.UUID(),
            server_default=sa.text("uuidv7()"),
            nullable=False,
        ),
    )
    op.create_unique_constraint(
        op.f("uq_service_principal_public_id"), "service_principal", ["public_id"]
    )
    op.add_column(
        "service_token",
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    # Q-adopt: the gate's sign-in finds a local account by e-mail, whatever the case.
    op.create_index(op.f("ix_person_email_lower"), "person", [sa.text("lower(email)")])
    _actions(_BEFORE + _ADDED)


def downgrade() -> None:
    events = sa.table("audit_event", sa.column("action", sa.Text))
    op.execute(events.delete().where(events.c.action.in_(_ADDED)))
    _actions(_BEFORE)
    op.drop_index(op.f("ix_person_email_lower"), "person")
    op.drop_column("service_token", "created_at")
    op.drop_constraint(op.f("uq_service_principal_public_id"), "service_principal")
    op.drop_column("service_principal", "public_id")
