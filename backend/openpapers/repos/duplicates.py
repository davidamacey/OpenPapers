"""``similar_pair``: what the pipeline finds, and what a person may see of it."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Row,
    cast,
    delete,
    func,
    literal,
    literal_column,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import BIT, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, aliased

from ..db.models import Blob, Chunk, DocReader, Document, Page, SimilarPair
from . import Query

# The first chunks of a content say what it is; a long manual is not read to the end.
_MAX_CHUNKS = 200


@dataclass(frozen=True)
class Wanted:
    """Which other contents to look for: pages within ``bits`` of this hash, and contents that
    name one of these numbers; at most ``limit`` of each."""

    phash: int | None
    bits: int
    words: Sequence[str]
    limit: int


@dataclass(frozen=True)
class Pair:
    """A found pair, with the lower blob id first."""

    a_blob_id: int
    b_blob_id: int
    kind: str
    score: float


def near_statement(blob_id: int, phash: int, bits: int, limit: int) -> Query:
    """Q-near-pages: the partial ``ix_page_first_phash``, read whole, one bit count a row."""
    differing = func.bit_count(cast(Page.phash.op("#")(literal(phash, BigInteger)), BIT(64)))
    return (
        select(Page.blob_id)
        # Written into the SQL so that the partial index matches in a generic plan too.
        .where(Page.page_no == literal_column("1"), Page.phash.is_not(None))
        .where(Page.blob_id != blob_id, differing <= bits)
        .order_by(differing, Page.blob_id)
        .limit(limit)
    )


def naming_statement(blob_id: int, words: Sequence[str], limit: int) -> Query:
    """Q-lex: GIN ``chunk (search)``, the contents that name one of these numbers."""
    wanted = func.websearch_to_tsquery(
        literal_column("'english'"), " or ".join(f'"{word}"' for word in words)
    )
    return (
        select(Chunk.blob_id)
        .where(Chunk.search.op("@@")(wanted), Chunk.blob_id != blob_id)
        .group_by(Chunk.blob_id)
        .order_by(Chunk.blob_id.desc())
        .limit(limit)
    )


def current_statement(blob_ids: Sequence[int]) -> Query:
    """Which of these are the current content of a document, with its date and first hash
    (``ix_document_current_blob_id``, unique ``page (blob_id, page_no)``)."""
    return (
        select(Document.current_blob_id, func.min(Document.doc_date), func.min(Page.phash))
        .outerjoin(
            Page,
            (Page.blob_id == Document.current_blob_id) & (Page.page_no == literal_column("1")),
        )
        .where(Document.current_blob_id.in_(blob_ids), Document.deleted_at.is_(None))
        .group_by(Document.current_blob_id)
    )


def texts_statement(blob_ids: Sequence[int]) -> Query:
    """The text of several contents at once (unique ``chunk (blob_id, recipe, ordinal)``)."""
    return (
        select(Chunk.blob_id, Chunk.text)
        .join(Blob, (Blob.id == Chunk.blob_id) & (Blob.recipe == Chunk.recipe))
        .where(Chunk.blob_id.in_(blob_ids), Chunk.ordinal < _MAX_CHUNKS)
        .order_by(Chunk.blob_id, Chunk.ordinal)
    )


def texts(session: Session, blob_ids: Sequence[int]) -> dict[int, str]:
    found: dict[int, list[str]] = {}
    for blob_id, text in session.execute(texts_statement(blob_ids)):
        found.setdefault(blob_id, []).append(text)
    return {blob_id: "\n".join(parts) for blob_id, parts in found.items()}


def candidates(
    session: Session, blob_id: int, wanted: Wanted
) -> list[tuple[int, int | None, date | None, str]]:
    """``(blob, hash, date, text)`` of the contents worth comparing."""
    found: list[int] = []
    if wanted.phash is not None:
        near = near_statement(blob_id, wanted.phash, wanted.bits, wanted.limit)
        found += session.scalars(near)
    if wanted.words:
        found += session.scalars(naming_statement(blob_id, wanted.words, wanted.limit))
    ids = list(dict.fromkeys(found))
    if not ids:
        return []
    held = session.execute(current_statement(ids)).all()
    text = texts(session, [row[0] for row in held])
    return [(key, hashed, day, text.get(key, "")) for key, day, hashed in held]


def replace(session: Session, blob_id: int, pairs: Sequence[Pair]) -> None:
    """The open pairs of a blob become these; what a person decided stays decided.

    Unique ``(a_blob_id, b_blob_id)`` and ``ix_similar_pair_b_blob_id``.
    """
    session.execute(
        delete(SimilarPair).where(
            or_(SimilarPair.a_blob_id == blob_id, SimilarPair.b_blob_id == blob_id),
            SimilarPair.state == "open",
        )
    )
    if pairs:
        session.execute(
            insert(SimilarPair)
            .values(
                [
                    {
                        "a_blob_id": p.a_blob_id,
                        "b_blob_id": p.b_blob_id,
                        "kind": p.kind,
                        "score": p.score,
                    }
                    for p in pairs
                ]
            )
            .on_conflict_do_nothing(index_elements=[SimilarPair.a_blob_id, SimilarPair.b_blob_id])
        )


def _held_by(person_id: int, blob_id: Any) -> Any:
    """The person's document of a content: ``ix_document_current_blob_id``, ``pk_doc_reader``."""
    return (
        select(func.min(Document.id))
        .join(DocReader, DocReader.document_id == Document.id)
        .where(
            DocReader.person_id == person_id,
            Document.current_blob_id == blob_id,
            Document.deleted_at.is_(None),
        )
        .correlate(SimilarPair)
        .scalar_subquery()
    )


def _visible(person_id: int) -> Query:
    a, b = (
        _held_by(person_id, column) for column in (SimilarPair.a_blob_id, SimilarPair.b_blob_id)
    )
    return select(
        SimilarPair.id,
        SimilarPair.public_id,
        SimilarPair.kind,
        SimilarPair.score,
        a.label("a_document_id"),
        b.label("b_document_id"),
    ).where(SimilarPair.state == literal_column("'open'"), a.is_not(None), b.is_not(None))


def list_statement(person_id: int, before: UUID | None, limit: int) -> Query:
    """Q-duplicates: ``ix_similar_pair_open``, keyset on the id."""
    statement = _visible(person_id)
    if before is not None:
        last = select(SimilarPair.id).where(SimilarPair.public_id == before).correlate(None)
        statement = statement.where(SimilarPair.id < last.scalar_subquery())
    return statement.order_by(SimilarPair.id.desc()).limit(limit)


async def list_page(
    session: AsyncSession, person_id: int, before: UUID | None, limit: int
) -> list[Row[Any]]:
    return list((await session.execute(list_statement(person_id, before, limit))).all())


async def get(session: AsyncSession, person_id: int, public_id: UUID) -> Row[Any] | None:
    """An open pair the person can read both sides of (unique ``similar_pair (public_id)``)."""
    statement = _visible(person_id).where(SimilarPair.public_id == public_id)
    return (await session.execute(statement)).first()


def documents_statement(person_id: int, document_ids: Sequence[int]) -> Query:
    """The documents of a page of pairs, read through ``doc_reader``."""
    return (
        select(
            Document.id,
            Document.public_id,
            Document.title,
            Document.doc_date,
            Document.added_at,
            Document.owner_id,
        )
        .join(DocReader, DocReader.document_id == Document.id)
        .where(DocReader.person_id == person_id, Document.id.in_(document_ids))
    )


async def documents(
    session: AsyncSession, person_id: int, document_ids: Sequence[int]
) -> list[Row[Any]]:
    return list((await session.execute(documents_statement(person_id, document_ids))).all())


def widens_statement(older_id: int, newer_id: int) -> Query:
    """Somebody who reads the older document and not the newer (``ix_doc_reader_document_id``)."""
    held = aliased(DocReader, name="held")
    return (
        select(DocReader.person_id)
        .where(
            DocReader.document_id == older_id,
            ~select(held.person_id)
            .where(held.document_id == newer_id, held.person_id == DocReader.person_id)
            .exists(),
        )
        .limit(1)
    )


async def widens(session: AsyncSession, older_id: int, newer_id: int) -> bool:
    """Whether the older document's readers are more than the newer's."""
    return (await session.execute(widens_statement(older_id, newer_id))).first() is not None


async def set_state(session: AsyncSession, pair_id: int, state: str) -> None:
    """Primary key."""
    await session.execute(update(SimilarPair).where(SimilarPair.id == pair_id).values(state=state))
