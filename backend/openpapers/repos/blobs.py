"""``blob`` and ``page`` as the pipeline writes them, and what processing changes on documents.

Access is never widened here: the documents made for an e-mail's attachments take the e-mail
document's owner, visibility and readers, who can already read the attachment inside it.
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import (
    ColumnElement,
    Select,
    delete,
    exists,
    func,
    literal,
    literal_column,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..pipeline.rows import AttachmentBlob, BlobFacts, PageRow
from ._pipeline_tables import blob, doc_reader, document, document_version, page, processing_run

_FACTS = (
    blob.c.id,
    blob.c.sha256,
    blob.c.kind,
    blob.c.mime,
    blob.c.recipe,
    blob.c.state,
    blob.c.page_count,
)


def get_statement(key: int | bytes) -> Select[int, bytes, str, str, int, str, int | None]:
    """By the primary key, or by the hash: unique ``blob (sha256)`` (Q-dedupe)."""
    wanted = blob.c.sha256 == key if isinstance(key, bytes) else blob.c.id == key
    return select(*_FACTS).where(wanted)


def get(session: Session, key: int | bytes) -> BlobFacts | None:
    """The blob with this id or this hash, if there is one."""
    row = session.execute(get_statement(key)).first()
    return None if row is None else BlobFacts(*row)


def set_content(session: Session, blob_id: int, *, mime: str, kind: str, size: int) -> None:
    """What the engine found the bytes to be. Primary key."""
    session.execute(
        update(blob).where(blob.c.id == blob_id).values(mime=mime, kind=kind, size_bytes=size)
    )


def set_state(session: Session, blob_id: int, state: str) -> bool:
    """Primary key. True when the state changed."""
    changed = session.execute(
        update(blob)
        .where(blob.c.id == blob_id, blob.c.state != state)
        .values(state=state)
        .returning(blob.c.id)
    )
    return changed.first() is not None


# Written into the SQL, not bound, so that the partial index matches in a generic plan too.
_PENDING: tuple[ColumnElement[str], ...] = (literal_column("'new'"), literal_column("'failed'"))


def pending_statement(max_attempts: int, limit: int) -> Select[int]:
    """Q-pending: partial ``blob (id) WHERE state IN ('new','failed')``; the runs by
    ``processing_run (blob_id, stage)``."""
    used_up = exists().where(
        processing_run.c.blob_id == blob.c.id,
        processing_run.c.state == "failed",
        processing_run.c.attempts >= max_attempts,
    )
    return (
        select(blob.c.id)
        .where(blob.c.state.in_(_PENDING), ~used_up)
        .order_by(blob.c.id)
        .limit(limit)
    )


def pending(session: Session, max_attempts: int, limit: int) -> list[int]:
    """Blobs that wait to be processed and have attempts left."""
    return list(session.scalars(pending_statement(max_attempts, limit)))


def pages_statement(blob_id: int) -> Select[int, float, float, int, str, str, int | None]:
    """Q-pages: unique ``page (blob_id, page_no)``."""
    return (
        select(
            page.c.page_no,
            page.c.width_pt,
            page.c.height_pt,
            page.c.rotation,
            page.c.text_source,
            page.c.ocr_state,
            page.c.phash,
        )
        .where(page.c.blob_id == blob_id)
        .order_by(page.c.page_no)
    )


def pages(session: Session, blob_id: int) -> list[PageRow]:
    """Every page of a blob; there are at most ``max_pages``."""
    return [PageRow(*row) for row in session.execute(pages_statement(blob_id))]


def replace_pages(session: Session, blob_id: int, rows: Sequence[PageRow]) -> None:
    """Q-pages: unique ``page (blob_id, page_no)``; sets ``blob.page_count``."""
    session.execute(delete(page).where(page.c.blob_id == blob_id, page.c.page_no > len(rows)))
    if rows:
        made = insert(page).values(
            [
                {
                    "blob_id": blob_id,
                    "page_no": row.page_no,
                    "width_pt": row.width_pt,
                    "height_pt": row.height_pt,
                    "rotation": row.rotation,
                    "text_source": row.text_source,
                    "ocr_state": row.ocr_state,
                    "phash": row.phash,
                }
                for row in rows
            ]
        )
        updated = ("width_pt", "height_pt", "rotation", "text_source", "ocr_state", "phash")
        session.execute(
            made.on_conflict_do_update(
                index_elements=[page.c.blob_id, page.c.page_no],
                set_={name: made.excluded[name] for name in updated},
            )
        )
    session.execute(update(blob).where(blob.c.id == blob_id).values(page_count=len(rows)))


def depth_statement(blob_id: int, limit: int) -> Select[int]:
    """``document (current_blob_id)``, then the primary key up the ``parent_id`` chain."""
    chain = (
        select(document.c.parent_id, literal(0).label("depth"))
        .where(document.c.current_blob_id == blob_id)
        .cte("chain", recursive=True)
    )
    chain = chain.union_all(
        select(document.c.parent_id, chain.c.depth + 1).where(
            document.c.id == chain.c.parent_id, chain.c.depth < limit
        )
    )
    return select(func.coalesce(func.max(chain.c.depth), 0))


def attachment_depth(session: Session, blob_id: int, limit: int) -> int:
    """How many e-mails deep a blob's documents are, counted up to ``limit``."""
    return int(session.execute(depth_statement(blob_id, limit)).scalar_one())


def link_attachment(session: Session, parent_blob_id: int, found: AttachmentBlob) -> int:
    """A child document of every document that holds the e-mail; the attachment's blob id.

    Set statements, idempotent. Unique ``blob (sha256)``, ``document (current_blob_id)``,
    ``document (parent_id)``, ``doc_reader (document_id)``.
    """
    session.execute(
        insert(blob)
        .values(sha256=found.sha256, size_bytes=found.size_bytes, mime=found.mime, kind=found.kind)
        .on_conflict_do_nothing(index_elements=[blob.c.sha256])
    )
    blob_id: int = session.execute(
        select(blob.c.id).where(blob.c.sha256 == found.sha256)
    ).scalar_one()
    child = document.alias("child")
    made = session.execute(
        insert(document)
        .from_select(
            [
                "owner_id",
                "source_id",
                "title",
                "current_blob_id",
                "visibility",
                "parent_id",
                "sensitive",
            ],
            select(
                document.c.owner_id,
                document.c.source_id,
                literal(found.filename),
                literal(blob_id),
                document.c.visibility,
                document.c.id,
                document.c.sensitive,
            ).where(
                document.c.current_blob_id == parent_blob_id,
                document.c.deleted_at.is_(None),
                ~exists().where(
                    child.c.parent_id == document.c.id, child.c.current_blob_id == blob_id
                ),
            ),
        )
        .returning(document.c.id)
    )
    ids = [row.id for row in made]
    if not ids:
        return blob_id
    session.execute(
        insert(document_version).from_select(
            ["document_id", "blob_id", "version_no", "filename", "created_by"],
            select(
                document.c.id,
                document.c.current_blob_id,
                literal(1),
                document.c.title,
                document.c.owner_id,
            ).where(document.c.id.in_(ids)),
        )
    )
    session.execute(
        insert(doc_reader)
        .from_select(
            ["document_id", "person_id"],
            select(document.c.id, doc_reader.c.person_id).where(
                document.c.id.in_(ids), doc_reader.c.document_id == document.c.parent_id
            ),
        )
        .on_conflict_do_nothing()
    )
    return blob_id


def touch_documents(session: Session, blob_id: int) -> None:
    """A finished processing is a change the suite feed must see (``document.revision``).

    ``document (current_blob_id)``.
    """
    session.execute(
        update(document)
        .where(document.c.current_blob_id == blob_id, document.c.deleted_at.is_(None))
        .values(revision=document.c.revision + 1, updated_at=func.now())
    )
