"""What ``purge_trash`` removes. The worker's: it acts for no person, so it reads no document for
anybody; what it deletes is what has been in the trash long enough."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime

from sqlalchemy import Delete, delete, exists, select, union
from sqlalchemy.orm import Session
from sqlalchemy.sql.dml import ReturningDelete

from ..db.models import Blob, Document, DocumentVersion, LibraryFile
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


def unused_blobs_statement(blob_ids: Sequence[int]) -> ReturningDelete[tuple[bytes]]:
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
) -> int:
    """Delete at most ``limit`` documents trashed before ``before``; how many.

    ``remove_content`` is called for each content that nothing uses any more, before the
    transaction ends: an upload of the same bytes waits for the rows until the files are gone.
    """
    ids = list(session.scalars(due_statement(before, limit)))
    if not ids:
        return 0
    left = list(session.scalars(left_behind_statement(ids)))
    blob_ids = list(session.scalars(blobs_statement(ids)))
    session.execute(documents_statement(ids))
    for unused in session.execute(unused_blobs_statement(blob_ids)):
        remove_content(unused.sha256)
    # What stays no longer has the readers it had through a share of the e-mail that went.
    if left:
        shares.recompute_left_behind(session, left)
    return len(ids)
