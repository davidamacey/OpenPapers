"""``blob`` and ``page`` as the pipeline writes them, and what processing changes on documents.

Access is never widened here: the documents made for an e-mail's attachments take the e-mail
document's owner, visibility and readers, who can already read the attachment inside it.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from sqlalchemy import (
    ColumnElement,
    Select,
    delete,
    exists,
    func,
    literal,
    literal_column,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from ..db.models import (
    Blob,
    DocReader,
    Document,
    DocumentTag,
    DocumentVersion,
    Page,
    ProcessingRun,
    Source,
    Tag,
)
from ..pipeline.rows import AttachmentBlob, BlobFacts, PageRow
from .documents import blob_statement
from .search import SENSITIVE_TAG

_FACTS = (
    Blob.id,
    Blob.sha256,
    Blob.kind,
    Blob.mime,
    Blob.recipe,
    Blob.state,
    Blob.page_count,
)


def get_statement(key: int | bytes) -> Select[int, bytes, str, str, int, str, int | None]:
    """By the primary key, or by the hash: unique ``blob (sha256)`` (Q-dedupe)."""
    wanted = Blob.sha256 == key if isinstance(key, bytes) else Blob.id == key
    return select(*_FACTS).where(wanted)


def get(session: Session, key: int | bytes) -> BlobFacts | None:
    """The blob with this id or this hash, if there is one."""
    row = session.execute(get_statement(key)).first()
    return None if row is None else BlobFacts(*row)


def set_content(session: Session, blob_id: int, *, mime: str, kind: str, size: int) -> None:
    """What the engine found the bytes to be. Primary key."""
    session.execute(
        update(Blob).where(Blob.id == blob_id).values(mime=mime, kind=kind, size_bytes=size)
    )


def set_state(session: Session, blob_id: int, state: str) -> bool:
    """Primary key. True when the state changed."""
    changed = session.execute(
        update(Blob)
        .where(Blob.id == blob_id, Blob.state != state)
        .values(state=state)
        .returning(Blob.id)
    )
    return changed.first() is not None


# Written into the SQL, not bound, so that the partial index matches in a generic plan too.
_PENDING: tuple[ColumnElement[str], ...] = (literal_column("'new'"), literal_column("'failed'"))


def pending_statement(max_attempts: int, limit: int) -> Select[int]:
    """Q-pending: partial ``blob (id) WHERE state IN ('new','failed')``; the runs by
    ``processing_run (blob_id, stage)``."""
    used_up = exists().where(
        ProcessingRun.blob_id == Blob.id,
        ProcessingRun.state == "failed",
        ProcessingRun.attempts >= max_attempts,
    )
    return select(Blob.id).where(Blob.state.in_(_PENDING), ~used_up).order_by(Blob.id).limit(limit)


def pending(session: Session, max_attempts: int, limit: int) -> list[int]:
    """Blobs that wait to be processed and have attempts left."""
    return list(session.scalars(pending_statement(max_attempts, limit)))


def recent_uploads_statement(window: timedelta) -> Select[int, str]:
    """The two newest documents of the window (``ix_document_added_at_id``), each source by its
    primary key: enough to tell one upload from a batch."""
    return (
        select(Document.current_blob_id, Source.kind)
        .join(Source, Source.id == Document.source_id)
        .where(Document.deleted_at.is_(None), Document.added_at > func.now() - window)
        .order_by(Document.added_at.desc(), Document.id.desc())
        .limit(2)
    )


def single_upload(session: Session, blob_id: int, window: timedelta) -> bool:
    """Whether the only document added lately holds this blob, and a person uploaded it."""
    found = session.execute(recent_uploads_statement(window)).all()
    return [tuple(row) for row in found] == [(blob_id, "upload")]


def pages_statement(blob_id: int) -> Select[int, float, float, int, str, str, int | None]:
    """Q-pages: unique ``page (blob_id, page_no)``."""
    return (
        select(
            Page.page_no,
            Page.width_pt,
            Page.height_pt,
            Page.rotation,
            Page.text_source,
            Page.ocr_state,
            Page.phash,
        )
        .where(Page.blob_id == blob_id)
        .order_by(Page.page_no)
    )


def pages(session: Session, blob_id: int) -> list[PageRow]:
    """Every page of a blob; there are at most ``max_pages``."""
    return [PageRow(*row) for row in session.execute(pages_statement(blob_id))]


def replace_pages(session: Session, blob_id: int, rows: Sequence[PageRow]) -> None:
    """Q-pages: unique ``page (blob_id, page_no)``; sets ``blob.page_count``."""
    session.execute(delete(Page).where(Page.blob_id == blob_id, Page.page_no > len(rows)))
    if rows:
        made = insert(Page).values(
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
                index_elements=[Page.blob_id, Page.page_no],
                set_={name: made.excluded[name] for name in updated},
            )
        )
    session.execute(update(Blob).where(Blob.id == blob_id).values(page_count=len(rows)))


def depth_statement(blob_id: int, limit: int) -> Select[int]:
    """``document (current_blob_id)``, then the primary key up the ``parent_id`` chain."""
    chain = (
        select(Document.parent_id, literal(0).label("depth"))
        .where(Document.current_blob_id == blob_id)
        .cte("chain", recursive=True)
    )
    chain = chain.union_all(
        select(Document.parent_id, chain.c.depth + 1).where(
            Document.id == chain.c.parent_id, chain.c.depth < limit
        )
    )
    return select(func.coalesce(func.max(chain.c.depth), 0))


def attachment_depth(session: Session, blob_id: int, limit: int) -> int:
    """How many e-mails deep a blob's documents are, counted up to ``limit``."""
    return int(session.execute(depth_statement(blob_id, limit)).scalar_one())


def inherited_sensitive() -> ColumnElement[bool]:
    """An attachment is as sensitive as its e-mail, whether that is marked or tagged
    (``pk_document_tag``)."""
    tagged = (
        select(DocumentTag.tag_id)
        .join(Tag, Tag.id == DocumentTag.tag_id)
        .where(DocumentTag.document_id == Document.id, func.lower(Tag.name) == SENSITIVE_TAG)
        .correlate(Document)
        .exists()
    )
    return or_(Document.sensitive, tagged)


def link_attachment(session: Session, parent_blob_id: int, found: AttachmentBlob) -> int:
    """A child document of every document that holds the e-mail; the attachment's blob id.

    Set statements, idempotent. Unique ``blob (sha256)``, ``document (current_blob_id)``,
    ``document (parent_id)``, ``doc_reader (document_id)``.
    """
    session.execute(
        insert(Blob)
        .values(sha256=found.sha256, size_bytes=found.size_bytes, mime=found.mime, kind=found.kind)
        .on_conflict_do_nothing(index_elements=[Blob.sha256])
    )
    # The lane-wide lookup of a blob by its hash; its row lock holds uploads of the same file back.
    blob_id: int = session.execute(blob_statement(found.sha256)).scalar_one()
    child = aliased(Document, name="child")
    made = session.execute(
        insert(Document)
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
                Document.owner_id,
                Document.source_id,
                literal(found.filename),
                literal(blob_id),
                Document.visibility,
                Document.id,
                inherited_sensitive(),
            ).where(
                Document.current_blob_id == parent_blob_id,
                Document.deleted_at.is_(None),
                ~exists().where(child.parent_id == Document.id, child.current_blob_id == blob_id),
            ),
        )
        .returning(Document.id)
    )
    ids = [row.id for row in made]
    if not ids:
        return blob_id
    session.execute(
        insert(DocumentVersion).from_select(
            ["document_id", "blob_id", "version_no", "filename", "created_by"],
            select(
                Document.id,
                Document.current_blob_id,
                literal(1),
                Document.title,
                Document.owner_id,
            ).where(Document.id.in_(ids)),
        )
    )
    session.execute(
        insert(DocReader)
        .from_select(
            ["document_id", "person_id"],
            select(Document.id, DocReader.person_id).where(
                Document.id.in_(ids), DocReader.document_id == Document.parent_id
            ),
        )
        .on_conflict_do_nothing()
    )
    # What an e-mail is tagged with, its attachments are too.
    session.execute(
        insert(DocumentTag)
        .from_select(
            ["document_id", "tag_id"],
            select(Document.id, DocumentTag.tag_id).where(
                Document.id.in_(ids), DocumentTag.document_id == Document.parent_id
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
        update(Document)
        .where(Document.current_blob_id == blob_id, Document.deleted_at.is_(None))
        .values(revision=Document.revision + 1, updated_at=func.now())
    )
