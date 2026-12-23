"""``tag``, ``document_tag`` and ``tag_rule``, and the dates the pipeline sets."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Date,
    Integer,
    Row,
    and_,
    cast,
    delete,
    func,
    insert,
    literal,
    literal_column,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ..db.models import DocReader, Document, DocumentTag, LibraryFile, Tag, TagRule
from . import Query
from .documents import DATE_SORT

_TAG = (Tag.id, Tag.public_id, Tag.name, Tag.colour)


def _tags() -> Query:
    return select(*_TAG)


def list_statement(limit: int) -> Query:
    """Every tag, by name (unique ``tag (name)``); there are at most ``limit``."""
    return _tags().order_by(Tag.name).limit(limit)


async def list_all(session: AsyncSession, limit: int) -> list[Row[Any]]:
    return list((await session.execute(list_statement(limit))).all())


async def by_public_ids(session: AsyncSession, public_ids: Sequence[UUID]) -> list[Row[Any]]:
    """Unique ``tag (public_id)``."""
    statement = _tags().where(Tag.public_id.in_(public_ids))
    return list((await session.execute(statement)).all())


async def by_name(session: AsyncSession, name: str) -> Row[Any] | None:
    """Without regard to case: a table of a few hundred rows at most."""
    statement = _tags().where(func.lower(Tag.name) == name.lower())
    return (await session.execute(statement)).first()


async def count(session: AsyncSession) -> int:
    return int((await session.execute(select(func.count()).select_from(Tag))).scalar_one())


async def add(session: AsyncSession, name: str, colour: str | None) -> UUID:
    statement = insert(Tag).values(name=name, colour=colour).returning(Tag.public_id)
    return (await session.execute(statement)).scalar_one()


async def change(session: AsyncSession, tag_id: int, **values: object) -> None:
    await session.execute(update(Tag).where(Tag.id == tag_id).values(**values))


async def remove(session: AsyncSession, tag_id: int) -> None:
    """Its documents and rules go with it (cascade)."""
    await session.execute(delete(Tag).where(Tag.id == tag_id))


def tagged_statement(tag_id: int) -> Query:
    """The documents of one tag (``ix_document_tag_tag_id``)."""
    return select(DocumentTag.document_id).where(DocumentTag.tag_id == tag_id)


async def touch_tagged(session: AsyncSession, tag_id: int) -> None:
    """A renamed or removed tag is a change the suite feed must see."""
    await session.execute(
        update(Document)
        .where(Document.id.in_(tagged_statement(tag_id)))
        .values(revision=Document.revision + 1, updated_at=func.current_timestamp())
    )


def of_document_statement(document_id: int) -> Query:
    """``pk_document_tag``."""
    return (
        select(*_TAG)
        .join(DocumentTag, DocumentTag.tag_id == Tag.id)
        .where(DocumentTag.document_id == document_id)
        .order_by(Tag.name)
    )


async def of_document(session: AsyncSession, document_id: int) -> list[Row[Any]]:
    return list((await session.execute(of_document_statement(document_id))).all())


async def put(
    session: AsyncSession, document_ids: Sequence[int] | Query, tag_ids: Sequence[int]
) -> None:
    """Add these tags to these documents; the ones they have stay (``pk_document_tag``)."""
    if not tag_ids:
        return
    await remove_from(session, document_ids, tag_ids)
    for tag_id in tag_ids:
        await session.execute(
            insert(DocumentTag).from_select(
                ["document_id", "tag_id"],
                select(Document.id, literal(tag_id)).where(Document.id.in_(document_ids)),
            )
        )


async def remove_from(
    session: AsyncSession, document_ids: Sequence[int] | Query, tag_ids: Sequence[int]
) -> None:
    """``pk_document_tag``."""
    if not tag_ids:
        return
    await session.execute(
        delete(DocumentTag).where(
            DocumentTag.document_id.in_(document_ids), DocumentTag.tag_id.in_(tag_ids)
        )
    )


def years_statement(person_id: int) -> Query:
    """The years of what the person may read, newest first, one index step a year.

    A family member reads most of the library: a join of their reader rows to the documents is
    a read of the whole table. Instead each step asks for the newest readable document before
    the year found last, walking ``ix_document_date_sort`` (dated) and ``ix_document_added_at_id``
    (undated: the year it was added) and probing ``pk_doc_reader``, until none is left.
    """

    def newest(year_of: Any, key: Any, *where: Any) -> Any:
        return (
            select(cast(func.extract("year", year_of), Integer))
            .join(
                DocReader,
                and_(DocReader.document_id == Document.id, DocReader.person_id == person_id),
            )
            .where(Document.deleted_at.is_(None), *where)
            .order_by(key.desc(), Document.id.desc())
            .limit(1)
            .scalar_subquery()
        )

    def before(year: Any) -> Any:
        """The newest year before ``year`` (None: any), or NULL."""
        day = DATE_SORT
        dated = [day > literal_column("'0001-01-01'")]
        undated: list[Any] = [Document.doc_date.is_(None)]
        if year is not None:
            # PostgreSQL turns the date into the session's midnight to compare with added_at.
            start = func.make_date(year, 1, 1, type_=Date)
            dated.append(day < start)
            undated.append(Document.added_at < start)
        return func.greatest(
            newest(Document.doc_date, day, *dated),
            newest(Document.added_at, Document.added_at, *undated),
        )

    found = select(before(None).label("year")).cte("years", recursive=True)
    found = found.union_all(select(before(found.c.year)).where(found.c.year.is_not(None)))
    return select(found.c.year).where(found.c.year.is_not(None)).order_by(found.c.year.desc())


async def years(session: AsyncSession, person_id: int) -> list[int]:
    return list((await session.execute(years_statement(person_id))).scalars())


_RULE = (
    TagRule.id,
    TagRule.public_id,
    TagRule.match,
    TagRule.algorithm,
    TagRule.enabled,
    TagRule.tag_id,
    Tag.public_id.label("tag_public_id"),
)


def _rules() -> Query:
    return select(*_RULE).join(Tag, Tag.id == TagRule.tag_id)


def rules_statement(limit: int) -> Query:
    """Every rule in the order made (``pk_tag_rule``); there are at most ``limit``."""
    return _rules().order_by(TagRule.id).limit(limit)


async def rules(session: AsyncSession, limit: int) -> list[Row[Any]]:
    return list((await session.execute(rules_statement(limit))).all())


async def rule(session: AsyncSession, public_id: UUID) -> Row[Any] | None:
    """Unique ``tag_rule (public_id)``."""
    statement = _rules().where(TagRule.public_id == public_id)
    return (await session.execute(statement)).first()


async def add_rule(
    session: AsyncSession, *, match: str, algorithm: str, tag_id: int, enabled: bool
) -> UUID:
    statement = (
        insert(TagRule)
        .values(match=match, algorithm=algorithm, tag_id=tag_id, enabled=enabled)
        .returning(TagRule.public_id)
    )
    return (await session.execute(statement)).scalar_one()


async def change_rule(session: AsyncSession, rule_id: int, **values: object) -> None:
    await session.execute(update(TagRule).where(TagRule.id == rule_id).values(**values))


async def remove_rule(session: AsyncSession, rule_id: int) -> None:
    await session.execute(delete(TagRule).where(TagRule.id == rule_id))


# The worker's, synchronous.


def enabled_rules(session: Session) -> list[tuple[str, str, int, str]]:
    """``(match, algorithm, tag id, tag name)``; a few hundred rows at most."""
    statement = (
        select(TagRule.match, TagRule.algorithm, TagRule.tag_id, Tag.name)
        .join(Tag, Tag.id == TagRule.tag_id)
        .where(TagRule.enabled)
        .order_by(TagRule.id)
    )
    return [(r.match, r.algorithm, r.tag_id, r.name) for r in session.execute(statement)]


def holders_statement(blob_id: int) -> Query:
    """The documents whose current content this is (``ix_document_current_blob_id``), with the
    time of the library file each came from (``ix_library_file_document_id``)."""
    return (
        select(Document.id, Document.title, Document.doc_date, func.min(LibraryFile.mtime))
        .outerjoin(LibraryFile, LibraryFile.document_id == Document.id)
        .where(Document.current_blob_id == blob_id, Document.deleted_at.is_(None))
        .group_by(Document.id, Document.title, Document.doc_date)
        .order_by(Document.id)
    )


def set_date(session: Session, document_id: int, day: date) -> None:
    """Primary key. A date somebody set stays."""
    session.execute(
        update(Document)
        .where(Document.id == document_id, Document.doc_date.is_(None))
        .values(doc_date=day)
    )


def tag(session: Session, document_ids: Sequence[int] | Query, tag_id: int) -> None:
    """Q-tag: ``pk_document_tag``; a tag that is there already stays."""
    session.execute(
        upsert(DocumentTag)
        .from_select(
            ["document_id", "tag_id"],
            select(Document.id, literal(tag_id)).where(Document.id.in_(document_ids)),
        )
        .on_conflict_do_nothing()
    )
