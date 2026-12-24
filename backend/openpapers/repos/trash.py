"""What ``purge_trash`` removes. The worker's: it acts for no person, so it reads no document for
anybody; what it deletes is what has been in the trash long enough."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime

from sqlalchemy import Delete, delete, exists, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningDelete, ReturningInsert

from ..db.models import Blob, Document, DocumentVersion, LibraryFile
from ..pipeline.rows import Purged
from . import Query, shares


def due_statement(before: datetime, limit: int) -> Query:
    """Q-purge: partial ``ix_document_deleted_at``. A document being restored is left alone."""
    return (
        select(Document.id)
        .where(Document.deleted_at < before)
        .order_by(Document.deleted_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )


def left_behind_statement(ids: Sequence[int]) -> Query:
    """The attachments that stay when these go (``ix_document_parent_id``)."""
    return select(Document.id).where(Document.parent_id.in_(ids), Document.id.not_in(ids))


def blobs_statement(ids: Sequence[int]) -> Query:
    """The contents these documents have held (``pk_document``,
    ``uq_document_version_document_id_version_no``), locked against a new upload of them."""
    held = union(
        select(Document.current_blob_id).where(Document.id.in_(ids)),
        select(DocumentVersion.blob_id).where(DocumentVersion.document_id.in_(ids)),
    )
    return select(Blob.id).where(Blob.id.in_(held)).order_by(Blob.id).with_for_update()


def documents_statement(ids: Sequence[int]) -> Delete:
    """Primary key; versions, shares, links, readers and tags go with them."""
    return delete(Document).where(Document.id.in_(ids))


def unused_blobs_statement(blob_ids: Sequence[int]) -> ReturningDelete[bytes]:
    """Those no document holds now (``ix_document_current_blob_id``,
    ``ix_document_version_blob_id``); pages, chunks and runs go with them. ``library_file`` has
    no index on ``blob_id``."""
    return (
        delete(Blob)
        .where(
            Blob.id.in_(blob_ids),
            ~exists().where(Document.current_blob_id == Blob.id),
            ~exists().where(DocumentVersion.blob_id == Blob.id),
            ~exists().where(LibraryFile.blob_id == Blob.id),
        )
        .returning(Blob.sha256)
    )


def purge(
    session: Session, before: datetime, limit: int, remove_content: Callable[[bytes], None]
) -> Purged:
    """Delete at most ``limit`` documents trashed before ``before``.

    ``remove_content`` is called for each content that nothing uses any more, before the
    transaction ends: an upload of the same bytes waits for the rows until the files are gone.
    It removes only what can be made again; originals are :func:`remove_originals`'s.
    """
    ids = list(session.scalars(due_statement(before, limit)))
    if not ids:
        return Purged(0, [])
    left = list(session.scalars(left_behind_statement(ids)))
    blob_ids = list(session.scalars(blobs_statement(ids)))
    session.execute(documents_statement(ids))
    unused = list(session.scalars(unused_blobs_statement(blob_ids)))
    for content in unused:
        remove_content(content)
    # What stays no longer has the readers it had through a share of the e-mail that went.
    if left:
        shares.recompute_left_behind(session, left)
    return Purged(len(ids), unused)


def library_holds_statement(contents: Sequence[bytes]) -> Query:
    """Those a library file has, whether or not it was brought in (``ix_library_file_sha256``)."""
    return select(LibraryFile.sha256).where(LibraryFile.sha256.in_(contents))


def claim_statement(contents: Sequence[bytes]) -> ReturningInsert[bytes]:
    """A row for each content that has none (``uq_blob_sha256``), to be rolled back: until then
    whoever would record one of them waits."""
    return (
        insert(Blob)
        .values([{"sha256": content, "size_bytes": 0} for content in contents])
        .on_conflict_do_nothing(index_elements=[Blob.sha256])
        .returning(Blob.sha256)
    )


def remove_originals(
    session: Session, contents: Sequence[bytes], remove_original: Callable[[bytes], None]
) -> None:
    """Call ``remove_original`` for each of the purged contents that still nothing holds.

    For after :func:`purge` has committed, so that a purge that fails deletes no original. The
    caller never commits ``session``. An ingest that stored the same bytes before its row was
    here to be seen stores them again (``pipeline.ingest.place_again``).
    """
    held = set(session.scalars(library_holds_statement(contents)))
    free = sorted(set(contents) - held)
    if free:
        for content in session.scalars(claim_statement(free)):
            remove_original(content)
