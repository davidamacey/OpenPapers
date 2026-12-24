"""The tables. Integer identity keys inside; ``public_id`` is what leaves the backend.

Every change here comes with a revision in ``migrations/versions`` in the same commit. The naming
convention is OpenSuite's (commit b724b6f): wrap an explicitly named constraint in ``op.f()``.
Each index names the query it serves in ``0001_initial``.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, ClassVar

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

EMBEDDING_DIM = 384
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

ROLES = ("admin", "member", "child")
TEAMS = ("family", "kids")
VISIBILITIES = ("private", "family", "household")
SOURCE_KINDS = ("upload", "library", "scanner", "mail")
BLOB_KINDS = ("pdf", "image", "office", "email", "text", "other")
BLOB_STATES = ("new", "processing", "ready", "failed")
TEXT_SOURCES = ("pdf", "ocr", "none")
OCR_STATES = ("not_needed", "pending", "done", "failed")
CHUNK_KINDS = ("text", "table", "caption", "email_header", "title")
PERMISSIONS = ("view", "edit")
RULE_ALGORITHMS = ("any", "all", "exact", "regex", "fuzzy")
STAGES = ("store", "analyze", "convert", "ocr", "layout", "chunk", "embed", "classify")
PAIR_KINDS = ("duplicate", "version", "related")
PAIR_STATES = ("open", "dismissed", "accepted")
STAGE_STATES = ("queued", "running", "done", "failed", "skipped", "waiting_gpu")
AUDIT_ACTIONS = (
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
    "principal_create",
    "token_create",
    "token_rotate",
    "token_revoke",
    "grant_add",
    "grant_remove",
    "service_refused",
)

SEARCH_EXPRESSION = (
    "setweight(to_tsvector('english', coalesce(heading, '')), 'A')"
    " || setweight(to_tsvector('english', text), 'B')"
)
# What the BM25 index of Q-lex holds and what its queries repeat: heading and text as one field
# (pg_textsearch's multi-column pattern; BM25 has no field weights). Written as PostgreSQL prints
# it back, so the models compare equal to the migration.
BM25_EXPRESSION = "(heading || ' ') || text"
BM25_INDEX = "ix_chunk_bm25"
# The date a document sorts by under ``sort=date``; undated ones come last.
DATE_SORT_EXPRESSION = "coalesce(doc_date, '0001-01-01')"

JsonDoc = JSON().with_variant(JSONB(), "postgresql")


def _one_of(column: str, values: tuple[str, ...], name: str) -> CheckConstraint:
    listed = ", ".join(f"'{value}'" for value in values)
    return CheckConstraint(f"{column} IN ({listed})", name=name)


class Base(DeclarativeBase):
    """Declarative base with the naming convention the migrations follow."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        str: Text,
        datetime: DateTime(timezone=True),
        date: Date,
        float: Double,
        bytes: LargeBinary,
    }


def _key() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


def _small_key() -> Mapped[int]:
    return mapped_column(SmallInteger, Identity(always=True), primary_key=True)


def _public_id() -> Mapped[uuid.UUID]:
    return mapped_column(server_default=func.uuidv7(), unique=True)


def _now() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def _fk(target: str, *, ondelete: str | None = None, **kwargs: Any) -> Any:
    return mapped_column(ForeignKey(f"{target}.id", ondelete=ondelete), **kwargs)


def _count(type_: type[Integer] = Integer, default: int = 0) -> Mapped[int]:
    return mapped_column(type_, server_default=text(str(default)))


class Person(Base):
    """Somebody who signs in."""

    __tablename__ = "person"
    __table_args__ = (
        _one_of("role", ROLES, "role"),
        Index("ix_person_email_lower", text("lower(email)")),
    )

    id: Mapped[int] = _small_key()
    public_id: Mapped[uuid.UUID] = _public_id()
    # ``local:<login>`` or ``gate:<Remote-User>``.
    subject: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    email: Mapped[str | None] = mapped_column(unique=True)
    role: Mapped[str]
    ask_enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    disabled_at: Mapped[datetime | None]
    password_argon2: Mapped[str | None]


class HouseholdSetting(Base):
    """What an admin sets for the whole household: one row, and none means every default."""

    __tablename__ = "household_setting"
    __table_args__ = (CheckConstraint("id = 1", name="one_row"),)

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    # Whether the purge of the trash deletes the stored originals too (repos/trash.py).
    purge_originals: Mapped[bool] = mapped_column(server_default=text("false"))
    updated_at: Mapped[datetime] = _now()
    updated_by: Mapped[int | None] = mapped_column(
        SmallInteger, ForeignKey("person.id", ondelete="SET NULL")
    )


class Team(Base):
    """Family or Kids."""

    __tablename__ = "team"
    __table_args__ = (_one_of("key", TEAMS, "key"),)

    id: Mapped[int] = _small_key()
    key: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]


class TeamMember(Base):
    """A person in a team."""

    __tablename__ = "team_member"
    __table_args__ = (Index("ix_team_member_person_id", "person_id"),)

    team_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("team.id", ondelete="CASCADE"), primary_key=True
    )
    person_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("person.id", ondelete="CASCADE"), primary_key=True
    )


class Source(Base):
    """Where documents come from."""

    __tablename__ = "source"
    __table_args__ = (
        _one_of("kind", SOURCE_KINDS, "kind"),
        _one_of("default_visibility", VISIBILITIES, "default_visibility"),
        UniqueConstraint("kind", "name"),
    )

    id: Mapped[int] = _small_key()
    public_id: Mapped[uuid.UUID] = _public_id()
    kind: Mapped[str]
    name: Mapped[str]
    owner_id: Mapped[int | None] = _fk("person")
    default_visibility: Mapped[str] = mapped_column(server_default="private")
    root: Mapped[str | None]
    settings: Mapped[dict[str, Any]] = mapped_column(JsonDoc, server_default=text("'{}'"))
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    last_scan_at: Mapped[datetime | None]
    scan_state: Mapped[str | None]
    # The number of the last library scan; a removal is believed when a later one reports it too.
    scan_no: Mapped[int] = _count()


class Blob(Base):
    """One content, shared by every document that holds the same bytes."""

    __tablename__ = "blob"
    __table_args__ = (
        _one_of("kind", BLOB_KINDS, "kind"),
        _one_of("state", BLOB_STATES, "state"),
        Index("ix_blob_pending", "id", postgresql_where=text("state IN ('new', 'failed')")),
    )

    id: Mapped[int] = _key()
    sha256: Mapped[bytes] = mapped_column(unique=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    mime: Mapped[str] = mapped_column(server_default="application/octet-stream")
    kind: Mapped[str] = mapped_column(server_default="other")
    page_count: Mapped[int | None]
    recipe: Mapped[int] = _count(SmallInteger, 1)
    state: Mapped[str] = mapped_column(server_default="new")
    created_at: Mapped[datetime] = _now()


class Document(Base):
    """A person's file."""

    __tablename__ = "document"
    __table_args__ = (
        _one_of("visibility", VISIBILITIES, "visibility"),
        Index(
            "ix_document_owner_id_added_at_id",
            "owner_id",
            text("added_at DESC"),
            text("id DESC"),
            # The library never lists the trash: partial like Q-list-all, so the planner takes it.
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_document_updated_at_id", "updated_at", "id"),
        Index(
            "ix_document_added_at_id",
            text("added_at DESC"),
            text("id DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "ix_document_date_sort",
            text(f"{DATE_SORT_EXPRESSION} DESC"),
            text("id DESC"),
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_document_current_blob_id", "current_blob_id"),
        Index("ix_document_parent_id", "parent_id"),
        Index(
            "ix_document_deleted_at",
            "deleted_at",
            postgresql_where=text("deleted_at IS NOT NULL"),
        ),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    owner_id: Mapped[int] = _fk("person")
    source_id: Mapped[int] = _fk("source")
    title: Mapped[str]
    current_blob_id: Mapped[int] = _fk("blob")
    visibility: Mapped[str] = mapped_column(server_default="private")
    doc_date: Mapped[date | None]
    added_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()
    revision: Mapped[int] = _count(Integer, 1)
    parent_id: Mapped[int | None] = _fk("document", ondelete="SET NULL")
    sensitive: Mapped[bool] = mapped_column(server_default=text("false"))
    deleted_at: Mapped[datetime | None]


class DocumentVersion(Base):
    """One content a document has held."""

    __tablename__ = "document_version"
    __table_args__ = (
        UniqueConstraint("document_id", "version_no"),
        Index("ix_document_version_blob_id", "blob_id"),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    document_id: Mapped[int] = _fk("document", ondelete="CASCADE")
    blob_id: Mapped[int] = _fk("blob")
    version_no: Mapped[int]
    filename: Mapped[str]
    created_by: Mapped[int | None] = _fk("person")
    created_at: Mapped[datetime] = _now()


class LibraryFile(Base):
    """A file of a folder indexed in place."""

    __tablename__ = "library_file"
    __table_args__ = (
        UniqueConstraint("source_id", "rel_path"),
        Index("ix_library_file_document_id", "document_id"),
        Index("ix_library_file_sha256", "sha256"),
        Index(
            "ix_library_file_pending",
            "id",
            postgresql_where=text("pending AND missing_scan IS NULL"),
        ),
    )

    id: Mapped[int] = _key()
    source_id: Mapped[int] = _fk("source", ondelete="CASCADE")
    rel_path: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    mtime: Mapped[datetime]
    blob_id: Mapped[int | None] = _fk("blob", ondelete="SET NULL")
    document_id: Mapped[int | None] = _fk("document", ondelete="SET NULL")
    seen_scan: Mapped[int] = _count()
    # The hash the last scan read, whether or not it has been ingested yet.
    sha256: Mapped[bytes | None]
    pending: Mapped[bool] = mapped_column(server_default=text("false"))
    missing_scan: Mapped[int | None]
    error_code: Mapped[str | None]


class MailAccount(Base):
    """An IMAP folder whose messages become documents; its password is a secret file."""

    __tablename__ = "mail_account"
    __table_args__ = (
        UniqueConstraint("owner_id", "host", "username", "folder"),
        UniqueConstraint("source_id"),
    )

    id: Mapped[int] = _small_key()
    source_id: Mapped[int] = _fk("source", ondelete="CASCADE")
    owner_id: Mapped[int] = _fk("person")
    host: Mapped[str]
    port: Mapped[int] = _count(Integer, 993)
    username: Mapped[str]
    secret_name: Mapped[str]
    folder: Mapped[str] = mapped_column(server_default="INBOX")
    rules: Mapped[list[Any]] = mapped_column(JsonDoc, server_default=text("'[]'"))
    last_uid: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    uid_validity: Mapped[int | None] = mapped_column(BigInteger)


class Page(Base):
    """One page of a blob's view PDF."""

    __tablename__ = "page"
    __table_args__ = (
        _one_of("text_source", TEXT_SOURCES, "text_source"),
        _one_of("ocr_state", OCR_STATES, "ocr_state"),
        UniqueConstraint("blob_id", "page_no"),
        Index("ix_page_ocr_pending", "id", postgresql_where=text("ocr_state = 'pending'")),
        Index(
            "ix_page_first_phash",
            "phash",
            "blob_id",
            postgresql_where=text("page_no = 1 AND phash IS NOT NULL"),
        ),
    )

    id: Mapped[int] = _key()
    blob_id: Mapped[int] = _fk("blob", ondelete="CASCADE")
    page_no: Mapped[int]
    width_pt: Mapped[float]
    height_pt: Mapped[float]
    rotation: Mapped[int] = _count(SmallInteger)
    text_source: Mapped[str] = mapped_column(server_default="none")
    ocr_state: Mapped[str] = mapped_column(server_default="not_needed")
    phash: Mapped[int | None] = mapped_column(BigInteger)


class Chunk(Base):
    """A passage with the boxes it covers."""

    __tablename__ = "chunk"
    __table_args__ = (
        _one_of("kind", CHUNK_KINDS, "kind"),
        UniqueConstraint("blob_id", "recipe", "ordinal"),
        Index("ix_chunk_search", "search", postgresql_using="gin"),
        Index(
            BM25_INDEX,
            text(f"({BM25_EXPRESSION})"),
            postgresql_using="bm25",
            postgresql_with={"text_config": "english"},
        ),
        Index("ix_chunk_needs_embedding", "id", postgresql_where=text("needs_embedding")),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    blob_id: Mapped[int] = _fk("blob", ondelete="CASCADE")
    recipe: Mapped[int] = mapped_column(SmallInteger)
    ordinal: Mapped[int]
    kind: Mapped[str]
    heading: Mapped[str] = mapped_column(server_default="")
    page_from: Mapped[int]
    page_to: Mapped[int]
    elements: Mapped[list[Any]] = mapped_column(JsonDoc, server_default=text("'[]'"))
    text: Mapped[str]
    token_count: Mapped[int]
    needs_embedding: Mapped[bool] = mapped_column(server_default="true")
    search: Mapped[Any] = mapped_column(TSVECTOR, Computed(SEARCH_EXPRESSION, persisted=True))


class EmbedModel(Base):
    """An embedding model that vectors were made with."""

    __tablename__ = "embed_model"

    id: Mapped[int] = _small_key()
    name: Mapped[str] = mapped_column(unique=True)
    revision: Mapped[str]
    dim: Mapped[int]


class ChunkEmbedding(Base):
    """A chunk's vector."""

    __tablename__ = "chunk_embedding"
    __table_args__ = (
        Index(
            "ix_chunk_embedding_embedding",
            "embedding",
            postgresql_using="vchordrq",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )

    chunk_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("chunk.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    model_id: Mapped[int] = _fk("embed_model")
    embedding: Mapped[Any] = mapped_column(VECTOR(EMBEDDING_DIM))


class DocReader(Base):
    """Every (person, document) that may be read."""

    __tablename__ = "doc_reader"
    __table_args__ = (Index("ix_doc_reader_document_id", "document_id"),)

    person_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("person.id", ondelete="CASCADE"), primary_key=True
    )
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )


class Share(Base):
    """One person or team a document is shared with."""

    __tablename__ = "share"
    __table_args__ = (
        _one_of("permission", PERMISSIONS, "permission"),
        CheckConstraint("(person_id IS NULL) <> (team_id IS NULL)", name="one_grantee"),
        UniqueConstraint("document_id", "person_id", "team_id", postgresql_nulls_not_distinct=True),
        Index("ix_share_person_id", "person_id"),
        Index("ix_share_team_id", "team_id"),
    )

    id: Mapped[int] = _key()
    document_id: Mapped[int] = _fk("document", ondelete="CASCADE")
    person_id: Mapped[int | None] = _fk("person", ondelete="CASCADE")
    team_id: Mapped[int | None] = _fk("team", ondelete="CASCADE")
    permission: Mapped[str]
    created_by: Mapped[int | None] = _fk("person")
    created_at: Mapped[datetime] = _now()


class ShareLink(Base):
    """A link a guest can open."""

    __tablename__ = "share_link"
    __table_args__ = (
        CheckConstraint("expires_at <= created_at + interval '90 days'", name="expiry"),
        Index("ix_share_link_document_id", "document_id"),
        Index(
            "ix_share_link_expires_at", "expires_at", postgresql_where=text("revoked_at IS NULL")
        ),
        Index("ix_share_link_created_by_created_at", "created_by", text("created_at DESC")),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    document_id: Mapped[int] = _fk("document", ondelete="CASCADE")
    token_sha256: Mapped[bytes] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    passphrase_argon2: Mapped[str | None]
    allow_download: Mapped[bool] = mapped_column(server_default=text("false"))
    max_uses: Mapped[int | None]
    uses: Mapped[int] = _count()
    created_by: Mapped[int] = _fk("person")
    created_at: Mapped[datetime] = _now()
    revoked_at: Mapped[datetime | None]


class Tag(Base):
    """A label."""

    __tablename__ = "tag"

    id: Mapped[int] = _small_key()
    public_id: Mapped[uuid.UUID] = _public_id()
    name: Mapped[str] = mapped_column(unique=True)
    colour: Mapped[str | None]


class DocumentTag(Base):
    """A tag on a document."""

    __tablename__ = "document_tag"
    __table_args__ = (Index("ix_document_tag_tag_id", "tag_id"),)

    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("document.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True
    )


class TagRule(Base):
    """Words that set a tag."""

    __tablename__ = "tag_rule"
    __table_args__ = (_one_of("algorithm", RULE_ALGORITHMS, "algorithm"),)

    id: Mapped[int] = _small_key()
    public_id: Mapped[uuid.UUID] = _public_id()
    match: Mapped[str]
    algorithm: Mapped[str]
    tag_id: Mapped[int] = _fk("tag", ondelete="CASCADE")
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))


class SimilarPair(Base):
    """Two contents that look like one another, and what somebody made of that."""

    __tablename__ = "similar_pair"
    __table_args__ = (
        _one_of("kind", PAIR_KINDS, "kind"),
        _one_of("state", PAIR_STATES, "state"),
        CheckConstraint("a_blob_id < b_blob_id", name="ordered"),
        UniqueConstraint("a_blob_id", "b_blob_id"),
        Index("ix_similar_pair_b_blob_id", "b_blob_id"),
        Index("ix_similar_pair_open", text("id DESC"), postgresql_where=text("state = 'open'")),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    a_blob_id: Mapped[int] = _fk("blob", ondelete="CASCADE")
    b_blob_id: Mapped[int] = _fk("blob", ondelete="CASCADE")
    score: Mapped[float] = mapped_column(Double)
    kind: Mapped[str]
    state: Mapped[str] = mapped_column(server_default="open")
    created_at: Mapped[datetime] = _now()


class ProcessingRun(Base):
    """The state of one stage of a blob."""

    __tablename__ = "processing_run"
    __table_args__ = (
        _one_of("stage", STAGES, "stage"),
        _one_of("state", STAGE_STATES, "state"),
        UniqueConstraint("blob_id", "stage"),
        Index(
            "ix_processing_run_state_stage",
            "state",
            "stage",
            postgresql_where=text("state <> 'done'"),
        ),
    )

    id: Mapped[int] = _key()
    blob_id: Mapped[int] = _fk("blob", ondelete="CASCADE")
    stage: Mapped[str]
    state: Mapped[str]
    attempts: Mapped[int] = _count()
    error_code: Mapped[str | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class ServicePrincipal(Base):
    """A program that calls the API."""

    __tablename__ = "service_principal"

    id: Mapped[int] = _small_key()
    public_id: Mapped[uuid.UUID] = _public_id()
    name: Mapped[str] = mapped_column(unique=True)


class ServiceToken(Base):
    """A principal's token, stored as its hash."""

    __tablename__ = "service_token"
    __table_args__ = (Index("ix_service_token_principal_id", "principal_id"),)

    id: Mapped[int] = _key()
    principal_id: Mapped[int] = _fk("service_principal", ondelete="CASCADE")
    token_sha256: Mapped[bytes] = mapped_column(unique=True)
    scopes: Mapped[list[str]] = mapped_column(ARRAY(Text).with_variant(JSON(), "sqlite"))
    created_at: Mapped[datetime] = _now()
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    last_used_at: Mapped[datetime | None]


class ServiceGrant(Base):
    """A person a principal may act for."""

    __tablename__ = "service_grant"

    principal_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("service_principal.id", ondelete="CASCADE"), primary_key=True
    )
    person_id: Mapped[int] = mapped_column(
        SmallInteger, ForeignKey("person.id", ondelete="CASCADE"), primary_key=True
    )


class AuditEvent(Base):
    """Who did what to a document; never its text or a question."""

    __tablename__ = "audit_event"
    __table_args__ = (
        _one_of("action", AUDIT_ACTIONS, "action"),
        Index("ix_audit_event_document_id_at", "document_id", text("at DESC")),
        Index("ix_audit_event_at", "at"),
    )

    id: Mapped[int] = _key()
    at: Mapped[datetime] = _now()
    actor_person_id: Mapped[int | None] = _fk("person", ondelete="SET NULL")
    actor_principal_id: Mapped[int | None] = _fk("service_principal", ondelete="SET NULL")
    action: Mapped[str]
    document_id: Mapped[int | None] = _fk("document", ondelete="SET NULL")
    detail: Mapped[dict[str, Any]] = mapped_column(JsonDoc, server_default=text("'{}'"))
