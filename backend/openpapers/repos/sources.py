"""``source``, ``library_file`` and ``mail_account``, and the documents they bring in.

The statements are synchronous: the worker calls them in its own transactions and the API through
``AsyncSession.run_sync``. A household has a handful of sources, so their lists are bounded and not
paged.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.models import (
    Blob,
    Document,
    DocumentTag,
    LibraryFile,
    MailAccount,
    Person,
    Source,
    Tag,
)
from . import Query, audit, documents, links, shares

MAX_SOURCES = 200

_SOURCE = (
    Source.id,
    Source.public_id,
    Source.kind,
    Source.name,
    Source.root,
    Source.owner_id,
    Source.default_visibility,
    Source.settings,
    Source.enabled,
    Source.last_scan_at,
    Source.scan_state,
)


@dataclass(frozen=True)
class SourceValues:
    """What a declaration or a request says about a source."""

    kind: str
    name: str
    root: str | None
    owner_id: int
    default_visibility: str
    settings: dict[str, Any]


@dataclass(frozen=True)
class FileRow:
    """A new row of ``library_file``."""

    source_id: int
    rel_path: str
    size_bytes: int
    mtime: datetime
    sha256: bytes | None
    pending: bool
    seen_scan: int


@dataclass(frozen=True)
class AccountValues:
    """A ``mail_account`` as the mail configuration declares it."""

    source_id: int
    owner_id: int
    host: str
    port: int
    username: str
    secret_name: str
    folder: str
    rules: list[dict[str, Any]]


# Sources


def get_statement(key: int | UUID) -> Query:
    """By the primary key, or ``uq_source_public_id``."""
    wanted = Source.public_id == key if isinstance(key, UUID) else Source.id == key
    return select(*_SOURCE).where(wanted)


def get(session: Session, key: int | UUID) -> Row[Any] | None:
    """One source."""
    return session.execute(get_statement(key)).first()


def list_statement() -> Query:
    """A table of a few rows."""
    return select(*_SOURCE).order_by(Source.kind, Source.name).limit(MAX_SOURCES)


def list_all(session: Session) -> list[Row[Any]]:
    """Every source."""
    return list(session.execute(list_statement()))


def file_counts_statement() -> Query:
    """Waiting and refused files per source: an aggregate over a source's own rows
    (``uq_library_file_source_id_rel_path``)."""
    return select(
        LibraryFile.source_id,
        func.count().filter(LibraryFile.pending).label("pending"),
        func.count(LibraryFile.error_code).label("refused"),
    ).group_by(LibraryFile.source_id)


def file_counts(session: Session) -> dict[int, tuple[int, int]]:
    """``{source id: (waiting, refused)}``."""
    rows = session.execute(file_counts_statement())
    return {row.source_id: (row.pending, row.refused) for row in rows}


def person_statement(subject: str) -> Query:
    """``uq_person_subject``."""
    return select(Person.id).where(Person.subject == subject, Person.disabled_at.is_(None))


def person_id(session: Session, subject: str) -> int | None:
    """Whose documents a declaration makes."""
    return session.execute(person_statement(subject)).scalar()


def named_statement(kind: str, name: str) -> Query:
    """``uq_source_kind_name``."""
    return select(Source.id).where(Source.kind == kind, Source.name == name)


def add(session: Session, values: SourceValues) -> UUID | None:
    """A new source; None when the kind already has one of that name."""
    try:
        with session.begin_nested():
            made = session.execute(
                insert(Source).values(**asdict(values)).returning(Source.public_id)
            )
            return made.scalar_one()
    except IntegrityError:
        return None


def declare(session: Session, values: SourceValues) -> int:
    """Make or update the source of a declaration; ``enabled`` stays as it was set."""
    found = session.execute(named_statement(values.kind, values.name)).scalar()
    if found is None:
        return int(
            session.execute(
                insert(Source).values(**asdict(values)).returning(Source.id)
            ).scalar_one()
        )
    session.execute(update(Source).where(Source.id == found).values(**asdict(values)))
    return int(found)


def change(session: Session, source_id: int, **values: object) -> None:
    """Primary key."""
    session.execute(update(Source).where(Source.id == source_id).values(**values))


def next_scan_no(session: Session, source_id: int) -> int:
    """Count a scan that is starting. Primary key."""
    statement = (
        update(Source)
        .where(Source.id == source_id)
        .values(scan_no=Source.scan_no + 1, scan_state="scanning")
        .returning(Source.scan_no)
    )
    return int(session.execute(statement).scalar_one())


def scanned(session: Session, source_id: int, state: str) -> None:
    """Record how a scan or a poll ended."""
    change(session, source_id, scan_state=state, last_scan_at=func.now())


# Library files

_FILE = (
    LibraryFile.id,
    LibraryFile.source_id,
    LibraryFile.rel_path,
    LibraryFile.size_bytes,
    LibraryFile.mtime,
    LibraryFile.sha256,
    LibraryFile.blob_id,
    LibraryFile.document_id,
    LibraryFile.pending,
    LibraryFile.missing_scan,
    LibraryFile.error_code,
)


def manifest_statement(source_id: int, after: str, limit: int) -> Query:
    """Q-scan-diff: ``uq_library_file_source_id_rel_path``, keyset by path."""
    return (
        select(LibraryFile.rel_path, LibraryFile.size_bytes, LibraryFile.mtime, LibraryFile.sha256)
        .where(LibraryFile.source_id == source_id, LibraryFile.rel_path > after)
        .order_by(LibraryFile.rel_path)
        .limit(limit)
    )


def manifest(session: Session, source_id: int, after: str, limit: int) -> list[Row[Any]]:
    """What the last scan saw, a page at a time."""
    return list(session.execute(manifest_statement(source_id, after, limit)))


def files_statement(source_id: int, rel_paths: Sequence[str]) -> Query:
    """Q-scan-diff: ``uq_library_file_source_id_rel_path``."""
    return select(*_FILE).where(
        LibraryFile.source_id == source_id, LibraryFile.rel_path.in_(rel_paths)
    )


def files(session: Session, source_id: int, rel_paths: Sequence[str]) -> dict[str, Row[Any]]:
    """The known files among these paths."""
    return {row.rel_path: row for row in session.execute(files_statement(source_id, rel_paths))}


def add_files(session: Session, rows: Sequence[FileRow]) -> None:
    """One statement for a batch."""
    if rows:
        session.execute(insert(LibraryFile), [asdict(row) for row in rows])


def change_files(session: Session, changes: Sequence[dict[str, Any]]) -> None:
    """Changes by primary key (``id`` in each), in one round trip."""
    if changes:
        session.execute(update(LibraryFile), list(changes))


def delete_files(session: Session, ids: Sequence[int]) -> None:
    """Primary key."""
    if ids:
        session.execute(delete(LibraryFile).where(LibraryFile.id.in_(ids)))


def pending_statement(limit: int) -> Query:
    """Q-backfill: partial ``ix_library_file_pending``, joined to the source by its key."""
    return (
        select(*_FILE, Source.root, Source.owner_id, Source.default_visibility)
        .join(Source, Source.id == LibraryFile.source_id)
        .where(
            LibraryFile.pending,
            LibraryFile.missing_scan.is_(None),
            Source.enabled,
            Source.kind == "library",
        )
        .order_by(LibraryFile.id)
        .limit(limit)
    )


def pending_files(session: Session, limit: int) -> list[Row[Any]]:
    """The files that wait to become documents, the longest known first."""
    return list(session.execute(pending_statement(limit)))


def same_content_statement(sha256: bytes, file_id: int) -> Query:
    """``ix_library_file_sha256``."""
    return (
        select(Source.root, LibraryFile.rel_path)
        .join(Source, Source.id == LibraryFile.source_id)
        .where(
            LibraryFile.sha256 == sha256,
            LibraryFile.id != file_id,
            LibraryFile.missing_scan.is_(None),
        )
        .limit(1)
    )


def same_content(session: Session, sha256: bytes, file_id: int) -> Row[Any] | None:
    """Another file that holds these bytes."""
    return session.execute(same_content_statement(sha256, file_id)).first()


def other_files_statement(document_id: int, file_id: int) -> Query:
    """``ix_library_file_document_id``."""
    return (
        select(LibraryFile.id)
        .where(LibraryFile.document_id == document_id, LibraryFile.id != file_id)
        .limit(1)
    )


def has_other_file(session: Session, document_id: int, file_id: int) -> bool:
    """Whether another file still stands for the document."""
    return session.execute(other_files_statement(document_id, file_id)).first() is not None


# Documents


def ensure_blob(session: Session, sha256: bytes, *, mime: str, kind: str, size: int) -> int:
    """The blob of this content, made when it is new (``uq_blob_sha256``)."""
    statement = documents.blob_statement(sha256)
    found = session.execute(statement).first()
    if found is not None:
        return int(found.id)
    try:
        with session.begin_nested():
            session.execute(
                insert(Blob).values(sha256=sha256, mime=mime, kind=kind, size_bytes=size)
            )
    except IntegrityError:
        pass  # An upload of the same file won the insert.
    return int(session.execute(statement).one().id)


def held(session: Session, owner_id: int, blob_id: int) -> bool:
    """Whether this person already has a document with this content."""
    return session.execute(documents.held_statement(owner_id, blob_id)).first() is not None


def tag_ids(session: Session, names: Sequence[str]) -> list[int]:
    """The tags of these names, made when new (``uq_tag_name``); a rule names a handful."""
    if not names:
        return []
    statement = select(Tag.id, Tag.name).where(Tag.name.in_(names))
    known = {row.name: row.id for row in session.execute(statement)}
    new = [{"name": name} for name in dict.fromkeys(names) if name not in known]
    if new:
        session.execute(insert(Tag), new)
        known = {row.name: row.id for row in session.execute(statement)}
    return [known[name] for name in dict.fromkeys(names)]


def add_document(session: Session, new: documents.NewDocument, tags: Sequence[str] = ()) -> int:
    """A document with its first version, its readers and its tags."""
    document_id = int(session.execute(documents.create_statement(new)).one().id)
    first = documents.NewVersion(new.blob_id, new.filename, new.owner_id, 1)
    session.execute(documents.version_statement(document_id, first))
    for statement in shares.reader_statements([document_id]):
        session.execute(statement)
    ids = tag_ids(session, tags)
    if ids:
        session.execute(
            insert(DocumentTag), [{"document_id": document_id, "tag_id": key} for key in ids]
        )
    return document_id


def document_statement(document_id: int) -> Query:
    """Primary key."""
    return select(Document.current_blob_id, Document.owner_id, Document.deleted_at).where(
        Document.id == document_id
    )


def add_version(session: Session, document_id: int, blob_id: int, filename: str) -> None:
    """The file of a document changed: a new current version, unless it is in the trash."""
    row = session.execute(document_statement(document_id)).one()
    if row.deleted_at is not None or row.current_blob_id == blob_id:
        return
    last = session.execute(documents.last_version_statement(document_id)).scalar() or 0
    version = documents.NewVersion(blob_id, filename, row.owner_id, last + 1)
    session.execute(documents.version_statement(document_id, version))
    session.execute(documents.change_statement(Document.id == document_id, current_blob_id=blob_id))


def trash(session: Session, document_id: int) -> None:
    """A document whose file is gone goes to the trash with its attachments; its links end."""
    row = session.execute(document_statement(document_id)).first()
    if row is None or row.deleted_at is not None:
        return
    tree = documents.subtree_statement([document_id])
    session.execute(
        documents.change_statement(
            Document.id.in_(tree) & Document.deleted_at.is_(None),
            deleted_at=func.current_timestamp(),
        )
    )
    session.execute(links.revoke_statement(tree))
    session.execute(audit.event_statement("delete", None, document_id))


# Mail accounts

_ACCOUNT = (
    MailAccount.id,
    MailAccount.source_id,
    MailAccount.owner_id,
    MailAccount.host,
    MailAccount.port,
    MailAccount.username,
    MailAccount.secret_name,
    MailAccount.folder,
    MailAccount.rules,
    MailAccount.last_uid,
    MailAccount.uid_validity,
)


def account_statement(source_id: int) -> Query:
    """``uq_mail_account_source_id``."""
    return select(*_ACCOUNT).where(MailAccount.source_id == source_id)


def account(session: Session, source_id: int) -> Row[Any] | None:
    """The mailbox of a mail source."""
    return session.execute(account_statement(source_id)).first()


def declare_account(session: Session, values: AccountValues) -> None:
    """Make or update the account of a mail source; what was read stays read."""
    if account(session, values.source_id) is None:
        session.execute(insert(MailAccount).values(**asdict(values)))
    else:
        session.execute(
            update(MailAccount)
            .where(MailAccount.source_id == values.source_id)
            .values(**asdict(values))
        )


def read_up_to(session: Session, account_id: int, uid: int, uid_validity: int) -> None:
    """The newest message handled. Primary key."""
    session.execute(
        update(MailAccount)
        .where(MailAccount.id == account_id)
        .values(last_uid=uid, uid_validity=uid_validity)
    )


def enabled_statement(kinds: Sequence[str]) -> Query:
    """A table of a few rows."""
    return (
        select(Source.id)
        .where(Source.kind.in_(kinds), Source.enabled)
        .order_by(Source.id)
        .limit(MAX_SOURCES)
    )


def enabled(session: Session, *kinds: str) -> list[int]:
    """The sources of these kinds that are on."""
    return list(session.scalars(enabled_statement(kinds)))
