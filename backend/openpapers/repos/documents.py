"""Documents and their versions. Every read joins ``doc_reader`` on the person who asks."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CTE,
    ColumnElement,
    Date,
    DateTime,
    Executable,
    Row,
    Select,
    and_,
    delete,
    exists,
    func,
    insert,
    literal,
    literal_column,
    or_,
    select,
    tuple_,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from ..db.models import (
    Blob,
    DocReader,
    Document,
    DocumentTag,
    DocumentVersion,
    Person,
    ProcessingRun,
    Share,
    Source,
    Tag,
    TeamMember,
)
from . import Query

SENSITIVE_TAG = "sensitive"

# The expression of ``ix_document_date_sort``; literal so that the planner matches the index.
_DATE_SORT = func.coalesce(Document.doc_date, literal_column("'0001-01-01'"))

_CARD = (
    Document.id,
    Document.public_id,
    Document.title,
    Document.visibility,
    Document.doc_date,
    Document.added_at,
    Document.updated_at,
    Document.revision,
    Document.sensitive,
    Document.deleted_at,
    Document.owner_id,
    Document.current_blob_id,
    Blob.sha256,
    Blob.size_bytes,
    Blob.mime,
    Blob.kind,
    Blob.page_count,
    Blob.recipe,
    Blob.state,
    Person.public_id.label("owner_public_id"),
    Person.display_name.label("owner_name"),
)


@dataclass(frozen=True)
class ListFilter:
    """What a page of the library shows."""

    scope: str = "all"
    sort: str = "added"
    tag: str | None = None
    kind: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    # For a program: only what may leave the house.
    outward: bool = False


@dataclass(frozen=True)
class After:
    """The last card of the page before: its sort value and public id."""

    value: datetime | date
    public_id: UUID


@dataclass(frozen=True)
class NewDocument:
    """A document and the file it starts with."""

    owner_id: int
    source_id: int
    title: str
    blob_id: int
    visibility: str
    filename: str


@dataclass(frozen=True)
class NewVersion:
    """One content of a document."""

    blob_id: int
    filename: str
    created_by: int
    number: int


def _teams_of(person_id: int) -> Query:
    return select(TeamMember.team_id).where(TeamMember.person_id == person_id)


def _grants(person_id: int, *more: ColumnElement[bool]) -> Query:
    """What is shared with the person or a team of theirs (``ix_share_person_id``,
    ``ix_share_team_id``). A share of an e-mail holds for its attachments too."""
    return select(Share.document_id).where(
        or_(Share.person_id == person_id, Share.team_id.in_(_teams_of(person_id))),
        *more,
    )


def lineage(*where: ColumnElement[bool]) -> CTE:
    """Each of these documents with itself and every e-mail it was attached to, as
    ``(document_id, holder_id, parent_id)``, up the ``parent_id`` chain (``pk_document``)."""
    chain = (
        select(Document.id.label("document_id"), Document.id.label("holder_id"), Document.parent_id)
        .where(*where)
        .cte("lineage", recursive=True)
    )
    above = aliased(Document, name="above")
    return chain.union_all(
        select(chain.c.document_id, above.id, above.parent_id).join(
            above, above.id == chain.c.parent_id
        )
    )


def _readable(person_id: int, *columns: Any) -> Query:
    """The one way documents are selected: through the person's ``doc_reader`` rows."""
    return (
        select(*columns)
        .select_from(DocReader)
        .join(Document, Document.id == DocReader.document_id)
        .join(Blob, Blob.id == Document.current_blob_id)
        .join(Person, Person.id == Document.owner_id)
        .where(DocReader.person_id == person_id)
    )


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time(), tzinfo=UTC)


def tagged_sensitive(document: Any = Document) -> ColumnElement[bool]:
    """Whether the document carries the ``sensitive`` tag (``pk_document_tag``)."""
    return exists(
        select(DocumentTag.tag_id)
        .join(Tag, Tag.id == DocumentTag.tag_id)
        .where(DocumentTag.document_id == document.id, func.lower(Tag.name) == SENSITIVE_TAG)
        .correlate(document)
    )


def may_leave(reader_id: int | None) -> list[ColumnElement[bool]]:
    """What may go to Ask or to a program: not sensitive, and its owner has not turned Ask off.

    Pages belong to content, not to a document: content that is also held as a sensitive document
    stays in, whichever document found it. ``reader_id`` narrows that second look to the reader's
    own documents; None looks at everybody's (the household feed).
    """
    twin = aliased(Document, name="twin")
    twins = select(twin.id).where(
        twin.current_blob_id == Document.current_blob_id,
        # Marked or tagged: the tag hides content as the mark does.
        or_(twin.sensitive.is_(True), tagged_sensitive(twin)),
        twin.deleted_at.is_(None),
    )
    if reader_id is not None:
        twin_reader = aliased(DocReader, name="twin_reader")
        twins = twins.join(
            twin_reader,
            and_(twin_reader.document_id == twin.id, twin_reader.person_id == reader_id),
        )
    return [
        Document.sensitive.is_(False),
        ~tagged_sensitive(),
        ~exists(twins.correlate(Document)),
        exists(
            select(Person.id)
            .where(Person.id == Document.owner_id, Person.ask_enabled.is_(True))
            .correlate(Document)
        ),
    ]


def library_filters(person_id: int, wanted: ListFilter) -> list[ColumnElement[bool]]:
    where: list[ColumnElement[bool]] = [Document.deleted_at.is_(None)]
    if wanted.scope == "trash":
        # Who may restore: the owner, and an admin who can read it (``ix_document_deleted_at``).
        admin = exists().where(Person.id == person_id, Person.role == "admin")
        where = [Document.deleted_at.is_not(None), or_(Document.owner_id == person_id, admin)]
    if wanted.outward:
        where += may_leave(person_id)
    if wanted.scope == "mine":
        where.append(Document.owner_id == person_id)
    elif wanted.scope == "shared":
        where += [
            Document.owner_id != person_id,
            Document.id.in_(subtree_statement(_grants(person_id))),
        ]
    elif wanted.scope == "family":
        where.append(Document.visibility.in_(("family", "household")))
    if wanted.kind:
        where.append(Blob.kind == wanted.kind)
    if wanted.tag:
        where.append(
            exists()
            .where(DocumentTag.document_id == Document.id, Tag.name == wanted.tag)
            .where(Tag.id == DocumentTag.tag_id)
        )
    # The document's own date, else the day it was added.
    undated = Document.doc_date.is_(None)
    if wanted.date_from:
        where.append(
            or_(
                Document.doc_date >= wanted.date_from,
                and_(undated, Document.added_at >= _midnight(wanted.date_from)),
            )
        )
    if wanted.date_to:
        where.append(
            or_(
                Document.doc_date <= wanted.date_to,
                and_(undated, Document.added_at < _midnight(wanted.date_to + timedelta(days=1))),
            )
        )
    return where


def list_statement(person_id: int, wanted: ListFilter, after: After | None, limit: int) -> Query:
    """Keyset page of cards: Q-list-mine, Q-list-all or Q-list-date by scope and sort."""
    key = _DATE_SORT if wanted.sort == "date" else Document.added_at
    statement = _readable(person_id, *_CARD).where(*library_filters(person_id, wanted))
    if after is not None:
        last = select(Document.id).where(Document.public_id == after.public_id).scalar_subquery()
        # Typed, so that PostgreSQL compares a date with a date and not with text.
        kind = Date() if wanted.sort == "date" else DateTime(timezone=True)
        value = literal(after.value, kind)
        statement = statement.where(tuple_(key, Document.id) < tuple_(value, last))
    return statement.order_by(key.desc(), Document.id.desc()).limit(limit)


def one_statement(
    person_id: int, public_id: UUID, *, include_deleted: bool = False, lock: bool = False
) -> Query:
    """One document the person may read (``uq_document_public_id``, ``pk_doc_reader``)."""
    holders = select(lineage(Document.public_id == public_id).c.holder_id)
    editable = (
        _grants(person_id, Share.permission == "edit", Share.document_id.in_(holders))
        .exists()
        .label("shared_edit")
    )
    statement = _readable(person_id, *_CARD, editable).where(Document.public_id == public_id)
    if not include_deleted:
        statement = statement.where(Document.deleted_at.is_(None))
    return statement.with_for_update(of=Document) if lock else statement


async def list_page(
    session: AsyncSession, person_id: int, wanted: ListFilter, after: After | None, limit: int
) -> list[Row[Any]]:
    """The cards of one page."""
    statement = list_statement(person_id, wanted, after, limit)
    return list((await session.execute(statement)).all())


async def get(
    session: AsyncSession,
    person_id: int,
    public_id: UUID,
    *,
    include_deleted: bool = False,
    lock: bool = False,
) -> Row[Any] | None:
    """The document, or nothing when it is not there or not this person's to read."""
    statement = one_statement(person_id, public_id, include_deleted=include_deleted, lock=lock)
    return (await session.execute(statement)).first()


def attachments_statement(person_id: int, parent_id: int, limit: int) -> Query:
    """An e-mail's attachment documents the person may read (``ix_document_parent_id``)."""
    return (
        _readable(person_id, Document.public_id, Document.title, Blob.mime, Blob.size_bytes)
        .where(Document.parent_id == parent_id, Document.deleted_at.is_(None))
        .order_by(Document.id)
        .limit(limit)
    )


async def attachments(
    session: AsyncSession, person_id: int, parent_id: int, limit: int
) -> list[Row[Any]]:
    """The documents made from an e-mail's attachments."""
    statement = attachments_statement(person_id, parent_id, limit)
    return list((await session.execute(statement)).all())


def content_statement(person_id: int, public_id: UUID, *, outward: bool) -> Query:
    """A document whose pages or bytes are about to be sent; ``outward``: to a program."""
    statement = one_statement(person_id, public_id)
    return statement.where(*may_leave(person_id)) if outward else statement


async def content(
    session: AsyncSession, person_id: int, public_id: UUID, *, outward: bool
) -> Row[Any] | None:
    """The document, when this person, or the program reading for them, may have its content."""
    statement = content_statement(person_id, public_id, outward=outward)
    return (await session.execute(statement)).first()


def versions_statement(document_id: int, before: int | None, limit: int) -> Query:
    """Q-versions: newest first (``uq_document_version_document_id_version_no``)."""
    statement = (
        select(
            DocumentVersion.public_id,
            DocumentVersion.version_no,
            DocumentVersion.filename,
            DocumentVersion.created_at,
            DocumentVersion.blob_id,
            Blob.size_bytes,
            Blob.kind,
        )
        .join(Blob, Blob.id == DocumentVersion.blob_id)
        .where(DocumentVersion.document_id == document_id)
    )
    if before is not None:
        statement = statement.where(DocumentVersion.version_no < before)
    return statement.order_by(DocumentVersion.version_no.desc()).limit(limit)


async def versions(
    session: AsyncSession, document_id: int, before: int | None, limit: int
) -> list[Row[Any]]:
    """One page of a document's versions."""
    return list((await session.execute(versions_statement(document_id, before, limit))).all())


def filename_statement(document_id: int, blob_id: int) -> Query:
    """The name the current content was uploaded with."""
    return (
        select(DocumentVersion.filename)
        .where(DocumentVersion.document_id == document_id, DocumentVersion.blob_id == blob_id)
        .order_by(DocumentVersion.version_no.desc())
        .limit(1)
    )


async def filename(session: AsyncSession, document_id: int, blob_id: int) -> str | None:
    """The file name of one content of the document."""
    return (await session.execute(filename_statement(document_id, blob_id))).scalar()


def stages_statement(blob_id: int) -> Query:
    """The stages of one blob (``uq_processing_run_blob_id_stage``)."""
    return (
        select(ProcessingRun.stage, ProcessingRun.state, ProcessingRun.error_code)
        .where(ProcessingRun.blob_id == blob_id)
        .order_by(ProcessingRun.id)
    )


async def stages(session: AsyncSession, blob_id: int) -> list[Row[Any]]:
    """What the pipeline did with the content."""
    return list((await session.execute(stages_statement(blob_id))).all())


def blob_statement(sha256: bytes) -> Query:
    """Q-dedupe (``uq_blob_sha256``); the lock makes two uploads of one file take turns."""
    return select(Blob.id, Blob.state, Blob.kind).where(Blob.sha256 == sha256).with_for_update()


async def ensure_blob(session: AsyncSession, sha256: bytes, size_bytes: int) -> Row[Any]:
    """The blob of this content, made when it is new; locked until commit."""
    found = (await session.execute(blob_statement(sha256))).first()
    if found is not None:
        return found
    try:
        async with session.begin_nested():
            await session.execute(insert(Blob).values(sha256=sha256, size_bytes=size_bytes))
    except IntegrityError:
        pass  # Another upload of the same file won the insert.
    return (await session.execute(blob_statement(sha256))).one()


def held_statement(owner_id: int, blob_id: int) -> Query:
    """The owner's document with this content (``ix_document_current_blob_id``)."""
    return (
        select(Document.public_id)
        .where(
            Document.current_blob_id == blob_id,
            Document.owner_id == owner_id,
            Document.deleted_at.is_(None),
        )
        .limit(1)
    )


async def held_by(session: AsyncSession, owner_id: int, blob_id: int) -> UUID | None:
    """The document by which this person already holds this content."""
    return (await session.execute(held_statement(owner_id, blob_id))).scalar()


async def upload_source_id(session: AsyncSession) -> int:
    """The seeded source of uploads (``uq_source_kind_name``)."""
    statement = select(Source.id).where(Source.kind == "upload", Source.name == "Uploads")
    return int((await session.execute(statement)).scalar_one())


def create_statement(new: NewDocument) -> Executable:
    """A new document; returns its id and public id."""
    return (
        insert(Document)
        .values(
            owner_id=new.owner_id,
            source_id=new.source_id,
            title=new.title,
            current_blob_id=new.blob_id,
            visibility=new.visibility,
        )
        .returning(Document.id, Document.public_id)
    )


async def create(session: AsyncSession, new: NewDocument) -> tuple[int, UUID]:
    """A document with its first version; the caller recomputes the readers."""
    document_id, public_id = (await session.execute(create_statement(new))).one()
    first = NewVersion(new.blob_id, new.filename, new.owner_id, 1)
    await add_version(session, document_id, first)
    return document_id, public_id


def last_version_statement(document_id: int) -> Query:
    """The newest version number (``uq_document_version_document_id_version_no``)."""
    return select(func.max(DocumentVersion.version_no)).where(
        DocumentVersion.document_id == document_id
    )


async def next_version_no(session: AsyncSession, document_id: int) -> int:
    """The number after the newest version; the caller holds the document's lock."""
    return int((await session.execute(last_version_statement(document_id))).scalar() or 0) + 1


async def add_version(session: AsyncSession, document_id: int, version: NewVersion) -> None:
    """Record one content of the document."""
    await session.execute(version_statement(document_id, version))


def version_statement(document_id: int, version: NewVersion) -> Executable:
    """One row of ``document_version``."""
    return insert(DocumentVersion).values(
        document_id=document_id,
        blob_id=version.blob_id,
        version_no=version.number,
        filename=version.filename,
        created_by=version.created_by,
    )


async def change(session: AsyncSession, document_id: int, **values: object) -> None:
    """Change a document; every change a reader of the feed must see bumps ``revision``."""
    await session.execute(change_statement(Document.id == document_id, **values))


def change_statement(which: ColumnElement[bool], **values: object) -> Executable:
    """A change of the documents ``which`` selects, with a new revision."""
    return (
        update(Document)
        .where(which)
        .values(revision=Document.revision + 1, updated_at=func.current_timestamp(), **values)
    )


def subtree_statement(document_ids: Sequence[int] | Query) -> Query:
    """These documents and every attachment below them (``ix_document_parent_id``).

    A query of ids is the start itself: wrapped in ``document.id IN (...)`` the planner reads the
    whole document table to match a few shares against it."""
    if isinstance(document_ids, Select):
        roots = document_ids.subquery("roots")
        start = select(roots.c[0].label("id"))
    else:
        start = select(Document.id).where(Document.id.in_(document_ids))
    tree = start.cte("subtree", recursive=True)
    tree = tree.union_all(select(Document.id).join(tree, Document.parent_id == tree.c.id))
    return select(tree.c.id)


def attachments_below(document_id: int) -> Query:
    """The attachments of one e-mail, however deep."""
    tree = subtree_statement([document_id]).subquery()
    return select(tree.c.id).where(tree.c.id != document_id)


async def change_attachments(
    session: AsyncSession, document_id: int, *where: ColumnElement[bool], **values: object
) -> None:
    """:func:`change` for every attachment of an e-mail (that meets ``where``), in one
    statement."""
    below = and_(Document.id.in_(attachments_below(document_id)), *where)
    await session.execute(change_statement(below, **values))


async def trash(session: AsyncSession, document_id: int) -> None:
    """Into the trash, and with it the attachments that are not there yet: they share the time."""
    await change(session, document_id, deleted_at=func.current_timestamp())
    await change_attachments(
        session, document_id, Document.deleted_at.is_(None), deleted_at=func.current_timestamp()
    )


async def restore(session: AsyncSession, document_id: int) -> None:
    """Out of the trash, and with it the attachments that went in when it did."""
    holder = aliased(Document, name="holder")
    went_in = select(holder.deleted_at).where(holder.id == document_id).scalar_subquery()
    await change_attachments(session, document_id, Document.deleted_at == went_in, deleted_at=None)
    await change(session, document_id, deleted_at=None)


async def discard(session: AsyncSession, document_id: int, blob_id: int) -> None:
    """Take back an upload that could not be queued: the document, then an unused blob."""
    await session.execute(delete(Document).where(Document.id == document_id))
    await session.execute(
        delete(Blob).where(
            Blob.id == blob_id,
            Blob.state == "new",
            ~exists().where(Document.current_blob_id == blob_id),
            ~exists().where(DocumentVersion.blob_id == blob_id),
        )
    )
