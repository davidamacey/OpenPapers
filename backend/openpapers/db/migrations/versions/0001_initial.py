"""People, documents, processing, chunks, sharing, tags, service access and audit.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-23

Self-contained on purpose: the value lists below are frozen with this revision and nothing is
imported from the application. Each index names the query it serves. ``mail_account`` arrives with
the e-mail source (phase 2).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.types import UserDefinedType

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = "'admin', 'member', 'child'"
TEAM_KEYS = "'family', 'kids'"
VISIBILITIES = "'private', 'family', 'household'"
SOURCE_KINDS = "'upload', 'library', 'scanner', 'mail'"
BLOB_KINDS = "'pdf', 'image', 'office', 'email', 'text', 'other'"
BLOB_STATES = "'new', 'processing', 'ready', 'failed'"
TEXT_SOURCES = "'pdf', 'ocr', 'none'"
OCR_STATES = "'not_needed', 'pending', 'done', 'failed'"
CHUNK_KINDS = "'text', 'table', 'caption', 'email_header', 'title'"
PERMISSIONS = "'view', 'edit'"
RULE_ALGORITHMS = "'any', 'all', 'exact', 'regex', 'fuzzy'"
STAGES = "'store', 'analyze', 'convert', 'ocr', 'layout', 'chunk', 'embed', 'classify'"
STAGE_STATES = "'queued', 'running', 'done', 'failed', 'skipped', 'waiting_gpu'"
AUDIT_ACTIONS = (
    "'view', 'download', 'share', 'unshare', 'link_create', 'link_open', 'link_revoke', "
    "'delete', 'restore', 'ask_cited'"
)
SEARCH_EXPRESSION = (
    "setweight(to_tsvector('english', coalesce(heading, '')), 'A')"
    " || setweight(to_tsvector('english', text), 'B')"
)
DATE_SORT_EXPRESSION = "coalesce(doc_date, '0001-01-01')"

# Children before the tables they reference.
TABLES = (
    "audit_event",
    "service_grant",
    "service_token",
    "service_principal",
    "processing_run",
    "tag_rule",
    "document_tag",
    "tag",
    "share_link",
    "share",
    "doc_reader",
    "chunk_embedding",
    "embed_model",
    "chunk",
    "page",
    "library_file",
    "document_version",
    "document",
    "blob",
    "source",
    "team_member",
    "team",
    "person",
)


class Vector384(UserDefinedType[list[float]]):
    """pgvector's ``vector(384)``."""

    cache_ok = True

    def get_col_spec(self, **_: object) -> str:
        return "VECTOR(384)"


def _key(type_: type[sa.types.TypeEngine[int]] = sa.BigInteger) -> sa.Column[int]:
    return sa.Column("id", type_, sa.Identity(always=True), nullable=False)


def _public_id() -> sa.Column[str]:
    return sa.Column("public_id", sa.Uuid, server_default=sa.text("uuidv7()"), nullable=False)


def _ref(
    name: str,
    *,
    nullable: bool = False,
    type_: type[sa.types.TypeEngine[int]] = sa.BigInteger,
) -> sa.Column[int]:
    return sa.Column(name, type_, autoincrement=False, nullable=nullable)


def _small_ref(name: str, *, nullable: bool = False) -> sa.Column[int]:
    return _ref(name, nullable=nullable, type_=sa.SmallInteger)


def _foreign_key(
    table: str, column: str, target: str, ondelete: str | None = None
) -> sa.Constraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete=ondelete,
    )


def _check(table: str, name: str, expression: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(expression, name=op.f(f"ck_{table}_{name}"))


def _one_of(table: str, column: str, values: str) -> sa.CheckConstraint:
    return _check(table, column, f"{column} IN ({values})")


def _pk(table: str, *columns: str) -> sa.PrimaryKeyConstraint:
    return sa.PrimaryKeyConstraint(*(columns or ("id",)), name=op.f(f"pk_{table}"))


def _unique(table: str, *columns: str) -> sa.UniqueConstraint:
    return sa.UniqueConstraint(*columns, name=op.f(f"uq_{table}_{'_'.join(columns)}"))


def _text(name: str, *, default: str | None = None, nullable: bool = False) -> sa.Column[str]:
    server_default = None if default is None else default
    return sa.Column(name, sa.Text, server_default=server_default, nullable=nullable)


def _int(
    name: str,
    *,
    default: int | None = None,
    nullable: bool = False,
    type_: type[sa.types.TypeEngine[int]] = sa.Integer,
) -> sa.Column[int]:
    server_default = None if default is None else sa.text(str(default))
    return sa.Column(name, type_, server_default=server_default, nullable=nullable)


def _flag(name: str, default: bool) -> sa.Column[bool]:
    return sa.Column(name, sa.Boolean, server_default=sa.text(str(default).lower()), nullable=False)


def _time(name: str, *, now: bool = False, nullable: bool = True) -> sa.Column[datetime]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if now else None,
        nullable=nullable and not now,
    )


def _json(name: str, empty: str) -> sa.Column[object]:
    return sa.Column(
        name, postgresql.JSONB, server_default=sa.text(f"'{empty}'::jsonb"), nullable=False
    )


def _index(
    name: str, table: str, columns: Sequence[str | sa.TextClause], *, where: str | None = None
) -> None:
    predicate = None if where is None else sa.text(where)
    op.create_index(op.f(name), table, list(columns), postgresql_where=predicate)


def _create_people() -> None:
    op.create_table(
        "person",
        _key(sa.SmallInteger),
        _public_id(),
        _text("subject"),
        _text("display_name"),
        _text("email", nullable=True),
        _text("role"),
        _flag("ask_enabled", True),
        _time("disabled_at"),
        _text("password_argon2", nullable=True),
        _pk("person"),
        _unique("person", "public_id"),
        _unique("person", "subject"),  # Q-signin.
        _unique("person", "email"),  # Q-signin-email.
        _one_of("person", "role", ROLES),
    )
    team = op.create_table(
        "team",
        _key(sa.SmallInteger),
        _text("key"),
        _text("name"),
        _pk("team"),
        _unique("team", "key"),
        _one_of("team", "key", TEAM_KEYS),
    )
    op.bulk_insert(team, [{"key": "family", "name": "Family"}, {"key": "kids", "name": "Kids"}])
    op.create_table(
        "team_member",
        _small_ref("team_id"),
        _small_ref("person_id"),
        _pk("team_member", "team_id", "person_id"),
        _foreign_key("team_member", "team_id", "team", "CASCADE"),
        _foreign_key("team_member", "person_id", "person", "CASCADE"),
    )
    _index("ix_team_member_person_id", "team_member", ["person_id"])  # Q-expand-access.


def _create_sources_and_blobs() -> None:
    source = op.create_table(
        "source",
        _key(sa.SmallInteger),
        _public_id(),
        _text("kind"),
        _text("name"),
        _small_ref("owner_id", nullable=True),
        _text("default_visibility", default="private"),
        _text("root", nullable=True),
        _json("settings", "{}"),
        _flag("enabled", True),
        _time("last_scan_at"),
        _text("scan_state", nullable=True),
        _pk("source"),
        _foreign_key("source", "owner_id", "person"),
        _unique("source", "public_id"),
        _unique("source", "kind", "name"),
        _one_of("source", "kind", SOURCE_KINDS),
        _one_of("source", "default_visibility", VISIBILITIES),
    )
    # The one source every upload belongs to.
    op.bulk_insert(source, [{"kind": "upload", "name": "Uploads"}])
    op.create_table(
        "blob",
        _key(),
        sa.Column("sha256", sa.LargeBinary, nullable=False),
        _int("size_bytes", type_=sa.BigInteger),
        _text("mime", default="application/octet-stream"),
        _text("kind", default="other"),
        _int("page_count", nullable=True),
        _int("recipe", default=1, type_=sa.SmallInteger),
        _text("state", default="new"),
        _time("created_at", now=True),
        _pk("blob"),
        _unique("blob", "sha256"),  # Q-dedupe.
        _one_of("blob", "kind", BLOB_KINDS),
        _one_of("blob", "state", BLOB_STATES),
    )
    # Q-pending.
    _index("ix_blob_pending", "blob", ["id"], where="state IN ('new', 'failed')")


def _create_documents() -> None:
    op.create_table(
        "document",
        _key(),
        _public_id(),
        _small_ref("owner_id"),
        _small_ref("source_id"),
        _text("title"),
        _ref("current_blob_id"),
        _text("visibility", default="private"),
        sa.Column("doc_date", sa.Date),
        _time("added_at", now=True),
        _time("updated_at", now=True),
        _int("revision", default=1),
        _ref("parent_id", nullable=True),
        _flag("sensitive", False),
        _time("deleted_at"),
        _pk("document"),
        _foreign_key("document", "owner_id", "person"),
        _foreign_key("document", "source_id", "source"),
        _foreign_key("document", "current_blob_id", "blob"),
        _foreign_key("document", "parent_id", "document", "SET NULL"),
        _unique("document", "public_id"),
        _one_of("document", "visibility", VISIBILITIES),
    )
    newest = [sa.text("added_at DESC"), sa.text("id DESC")]
    # Q-list-mine (the trash is never listed here, so partial like Q-list-all).
    _index(
        "ix_document_owner_id_added_at_id",
        "document",
        ["owner_id", *newest],
        where="deleted_at IS NULL",
    )
    _index("ix_document_updated_at_id", "document", ["updated_at", "id"])  # Q-feed.
    # Q-list-all.
    _index("ix_document_added_at_id", "document", newest, where="deleted_at IS NULL")
    # Q-list-date.
    _index(
        "ix_document_date_sort",
        "document",
        [sa.text(f"{DATE_SORT_EXPRESSION} DESC"), sa.text("id DESC")],
        where="deleted_at IS NULL",
    )
    _index("ix_document_current_blob_id", "document", ["current_blob_id"])  # Q-docs-of-blob.
    _index("ix_document_parent_id", "document", ["parent_id"])  # Cascade from the parent.
    # Q-purge.
    _index("ix_document_deleted_at", "document", ["deleted_at"], where="deleted_at IS NOT NULL")
    op.create_table(
        "document_version",
        _key(),
        _public_id(),
        _ref("document_id"),
        _ref("blob_id"),
        _int("version_no"),
        _text("filename"),
        _small_ref("created_by", nullable=True),
        _time("created_at", now=True),
        _pk("document_version"),
        _foreign_key("document_version", "document_id", "document", "CASCADE"),
        _foreign_key("document_version", "blob_id", "blob"),
        _foreign_key("document_version", "created_by", "person"),
        _unique("document_version", "public_id"),
        _unique("document_version", "document_id", "version_no"),  # Q-versions.
    )
    _index("ix_document_version_blob_id", "document_version", ["blob_id"])  # Blob delete.
    op.create_table(
        "library_file",
        _key(),
        _small_ref("source_id"),
        _text("rel_path"),
        _int("size_bytes", type_=sa.BigInteger),
        _time("mtime", nullable=False),
        _ref("blob_id", nullable=True),
        _ref("document_id", nullable=True),
        _int("seen_scan", default=0),
        _pk("library_file"),
        _foreign_key("library_file", "source_id", "source", "CASCADE"),
        _foreign_key("library_file", "blob_id", "blob"),
        _foreign_key("library_file", "document_id", "document", "SET NULL"),
        _unique("library_file", "source_id", "rel_path"),  # Q-scan-diff.
    )
    _index("ix_library_file_document_id", "library_file", ["document_id"])


def _create_content() -> None:
    op.create_table(
        "page",
        _key(),
        _ref("blob_id"),
        _int("page_no"),
        sa.Column("width_pt", sa.Double, nullable=False),
        sa.Column("height_pt", sa.Double, nullable=False),
        _int("rotation", default=0, type_=sa.SmallInteger),
        _text("text_source", default="none"),
        _text("ocr_state", default="not_needed"),
        _int("phash", nullable=True, type_=sa.BigInteger),
        _pk("page"),
        _foreign_key("page", "blob_id", "blob", "CASCADE"),
        _unique("page", "blob_id", "page_no"),  # Q-pages.
        _one_of("page", "text_source", TEXT_SOURCES),
        _one_of("page", "ocr_state", OCR_STATES),
    )
    # Q-ocr-queue.
    _index("ix_page_ocr_pending", "page", ["id"], where="ocr_state = 'pending'")
    op.create_table(
        "chunk",
        _key(),
        _public_id(),
        _ref("blob_id"),
        _int("recipe", type_=sa.SmallInteger),
        _int("ordinal"),
        _text("kind"),
        _text("heading", default=""),
        _int("page_from"),
        _int("page_to"),
        _json("elements", "[]"),
        _text("text"),
        _int("token_count"),
        _flag("needs_embedding", True),
        sa.Column(
            "search",
            postgresql.TSVECTOR,
            sa.Computed(SEARCH_EXPRESSION, persisted=True),
            nullable=False,
        ),
        _pk("chunk"),
        _foreign_key("chunk", "blob_id", "blob", "CASCADE"),
        _unique("chunk", "public_id"),
        _unique("chunk", "blob_id", "recipe", "ordinal"),  # Q-replace-chunks.
        _one_of("chunk", "kind", CHUNK_KINDS),
    )
    # Q-lex.
    op.create_index(op.f("ix_chunk_search"), "chunk", ["search"], postgresql_using="gin")
    _index("ix_chunk_needs_embedding", "chunk", ["id"], where="needs_embedding")  # Q-embed.
    op.create_table(
        "embed_model",
        _key(sa.SmallInteger),
        _text("name"),
        _text("revision"),
        _int("dim"),
        _pk("embed_model"),
        _unique("embed_model", "name"),
    )
    op.create_table(
        "chunk_embedding",
        _ref("chunk_id"),
        _small_ref("model_id"),
        sa.Column("embedding", Vector384, nullable=False),
        _pk("chunk_embedding", "chunk_id"),
        _foreign_key("chunk_embedding", "chunk_id", "chunk", "CASCADE"),
        _foreign_key("chunk_embedding", "model_id", "embed_model"),
    )
    # Q-vec.
    op.create_index(
        op.f("ix_chunk_embedding_embedding"),
        "chunk_embedding",
        ["embedding"],
        postgresql_using="vchordrq",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    # The width of OpenSuite's 0002_vector_search_width (its docstring holds the measurement).
    op.execute("ALTER INDEX ix_chunk_embedding_embedding SET (epsilon = 1.4)")


def _create_access() -> None:
    op.create_table(
        "doc_reader",
        _small_ref("person_id"),
        _ref("document_id"),
        _pk("doc_reader", "person_id", "document_id"),  # Q-access.
        _foreign_key("doc_reader", "person_id", "person", "CASCADE"),
        _foreign_key("doc_reader", "document_id", "document", "CASCADE"),
    )
    _index("ix_doc_reader_document_id", "doc_reader", ["document_id"])  # Q-reexpand.
    op.create_table(
        "share",
        _key(),
        _ref("document_id"),
        _small_ref("person_id", nullable=True),
        _small_ref("team_id", nullable=True),
        _text("permission"),
        _small_ref("created_by", nullable=True),
        _time("created_at", now=True),
        _pk("share"),
        _foreign_key("share", "document_id", "document", "CASCADE"),
        _foreign_key("share", "person_id", "person", "CASCADE"),
        _foreign_key("share", "team_id", "team", "CASCADE"),
        _foreign_key("share", "created_by", "person"),
        sa.UniqueConstraint(
            "document_id",
            "person_id",
            "team_id",
            name=op.f("uq_share_document_id_person_id_team_id"),
            postgresql_nulls_not_distinct=True,
        ),
        _one_of("share", "permission", PERMISSIONS),
        _check("share", "one_grantee", "(person_id IS NULL) <> (team_id IS NULL)"),
    )
    _index("ix_share_person_id", "share", ["person_id"])
    _index("ix_share_team_id", "share", ["team_id"])
    op.create_table(
        "share_link",
        _key(),
        _public_id(),
        _ref("document_id"),
        sa.Column("token_sha256", sa.LargeBinary, nullable=False),
        _time("expires_at", nullable=False),
        _text("passphrase_argon2", nullable=True),
        _flag("allow_download", False),
        _int("max_uses", nullable=True),
        _int("uses", default=0),
        _small_ref("created_by"),
        _time("created_at", now=True),
        _time("revoked_at"),
        _pk("share_link"),
        _foreign_key("share_link", "document_id", "document", "CASCADE"),
        _foreign_key("share_link", "created_by", "person"),
        _unique("share_link", "public_id"),
        _unique("share_link", "token_sha256"),  # Q-link-open.
        _check("share_link", "expiry", "expires_at <= created_at + interval '90 days'"),
    )
    _index("ix_share_link_document_id", "share_link", ["document_id"])
    _index("ix_share_link_expires_at", "share_link", ["expires_at"], where="revoked_at IS NULL")
    # Q-my-links.
    _index(
        "ix_share_link_created_by_created_at",
        "share_link",
        ["created_by", sa.text("created_at DESC")],
    )


def _create_tags_and_processing() -> None:
    op.create_table(
        "tag",
        _key(sa.SmallInteger),
        _text("name"),
        _text("colour", nullable=True),
        _pk("tag"),
        _unique("tag", "name"),
    )
    op.create_table(
        "document_tag",
        _ref("document_id"),
        _small_ref("tag_id"),
        _pk("document_tag", "document_id", "tag_id"),
        _foreign_key("document_tag", "document_id", "document", "CASCADE"),
        _foreign_key("document_tag", "tag_id", "tag", "CASCADE"),
    )
    _index("ix_document_tag_tag_id", "document_tag", ["tag_id"])  # Q-tag-filter.
    op.create_table(
        "tag_rule",
        _key(sa.SmallInteger),
        _text("match"),
        _text("algorithm"),
        _small_ref("tag_id"),
        _flag("enabled", True),
        _pk("tag_rule"),
        _foreign_key("tag_rule", "tag_id", "tag", "CASCADE"),
        _one_of("tag_rule", "algorithm", RULE_ALGORITHMS),
    )
    op.create_table(
        "processing_run",
        _key(),
        _ref("blob_id"),
        _text("stage"),
        _text("state"),
        _int("attempts", default=0),
        _text("error_code", nullable=True),
        _time("started_at"),
        _time("finished_at"),
        _pk("processing_run"),
        _foreign_key("processing_run", "blob_id", "blob", "CASCADE"),
        _unique("processing_run", "blob_id", "stage"),  # Q-stage-upsert.
        _one_of("processing_run", "stage", STAGES),
        _one_of("processing_run", "state", STAGE_STATES),
    )
    # Q-status.
    _index(
        "ix_processing_run_state_stage",
        "processing_run",
        ["state", "stage"],
        where="state <> 'done'",
    )


def _create_service_and_audit() -> None:
    op.create_table(
        "service_principal",
        _key(sa.SmallInteger),
        _text("name"),
        _pk("service_principal"),
        _unique("service_principal", "name"),
    )
    op.create_table(
        "service_token",
        _key(),
        _small_ref("principal_id"),
        sa.Column("token_sha256", sa.LargeBinary, nullable=False),
        sa.Column("scopes", postgresql.ARRAY(sa.Text), nullable=False),
        _time("expires_at", nullable=False),
        _time("revoked_at"),
        _time("last_used_at"),
        _pk("service_token"),
        _foreign_key("service_token", "principal_id", "service_principal", "CASCADE"),
        _unique("service_token", "token_sha256"),
    )
    _index("ix_service_token_principal_id", "service_token", ["principal_id"])
    op.create_table(
        "service_grant",
        _small_ref("principal_id"),
        _small_ref("person_id"),
        _pk("service_grant", "principal_id", "person_id"),
        _foreign_key("service_grant", "principal_id", "service_principal", "CASCADE"),
        _foreign_key("service_grant", "person_id", "person", "CASCADE"),
    )
    op.create_table(
        "audit_event",
        _key(),
        _time("at", now=True),
        _small_ref("actor_person_id", nullable=True),
        _small_ref("actor_principal_id", nullable=True),
        _text("action"),
        _ref("document_id", nullable=True),
        _json("detail", "{}"),
        _pk("audit_event"),
        _foreign_key("audit_event", "actor_person_id", "person", "SET NULL"),
        _foreign_key("audit_event", "actor_principal_id", "service_principal", "SET NULL"),
        _foreign_key("audit_event", "document_id", "document", "SET NULL"),
        _one_of("audit_event", "action", AUDIT_ACTIONS),
    )
    # Q-doc-audit.
    _index("ix_audit_event_document_id_at", "audit_event", ["document_id", sa.text("at DESC")])
    _index("ix_audit_event_at", "audit_event", ["at"])  # Q-prune.


def upgrade() -> None:
    # vchord brings vector with it.
    op.execute("CREATE EXTENSION IF NOT EXISTS vchord CASCADE")
    _create_people()
    _create_sources_and_blobs()
    _create_documents()
    _create_content()
    _create_access()
    _create_tags_and_processing()
    _create_service_and_audit()


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
    op.execute("DROP EXTENSION IF EXISTS vchord")
    op.execute("DROP EXTENSION IF EXISTS vector")
