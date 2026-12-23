"""Every query of search and Ask (plan section 12.2).

Each query is built by a ``*_statement`` function, so the plan tests explain exactly what runs.
Every statement that reads a document joins ``doc_reader`` on the asking person and skips deleted
documents: permissions are part of the candidate queries, never applied afterwards.

The tables are those of plan section 9, named here with only the columns these queries read.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    Boolean,
    ColumnElement,
    Date,
    DateTime,
    Float,
    Integer,
    Row,
    Select,
    Text,
    Uuid,
    and_,
    bindparam,
    case,
    cast,
    column,
    exists,
    func,
    literal,
    select,
    table,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.ext.asyncio import AsyncSession

from ..schemas.search import SearchFilters

# Control characters around a match in a headline; they are turned into ranges, never sent.
MARK_START, MARK_STOP = "\x02", "\x03"
_HEADLINE = f'StartSel="{MARK_START}", StopSel="{MARK_STOP}", MaxWords=35, MinWords=15'
# Matches of a word that are ranked: the newest. Ranking reads every match's tsvector
# (PostgreSQL documentation 12.3.3), so a common word is bounded; OpenSuite's measured value.
RANK_WINDOW = 10_000
SENSITIVE_TAG = "sensitive"
EMBEDDING_DIM = 384

chunk = table(
    "chunk",
    column("id", BigInteger),
    column("public_id", Uuid),
    column("blob_id", BigInteger),
    column("kind", Text),
    column("page_from", Integer),
    column("elements", JSONB),
    column("text", Text),
    column("search", TSVECTOR),
)
chunk_embedding = table(
    "chunk_embedding",
    column("chunk_id", BigInteger),
    column("model_id", Integer),
    column("embedding", VECTOR(EMBEDDING_DIM)),
)
embed_model = table("embed_model", column("id", Integer), column("name", Text))
document = table(
    "document",
    column("id", BigInteger),
    column("public_id", Uuid),
    column("owner_id", BigInteger),
    column("current_blob_id", BigInteger),
    column("title", Text),
    column("visibility", Text),
    column("doc_date", Date),
    column("added_at", DateTime(timezone=True)),
    column("sensitive", Boolean),
    column("deleted_at", DateTime(timezone=True)),
)
doc_reader = table("doc_reader", column("document_id", BigInteger), column("person_id", BigInteger))
blob = table("blob", column("id", BigInteger), column("kind", Text))
person = table(
    "person",
    column("id", BigInteger),
    column("public_id", Uuid),
    column("display_name", Text),
    column("ask_enabled", Boolean),
    column("disabled_at", DateTime(timezone=True)),
)
tag = table("tag", column("id", BigInteger), column("name", Text))
document_tag = table(
    "document_tag", column("document_id", BigInteger), column("tag_id", BigInteger)
)

# A select of any number of columns.
Query = Select[*tuple[Any, ...]]


@dataclass(frozen=True)
class Reading:
    """Who is looking, in what, and whether the passages are for Ask."""

    person_id: int
    filters: SearchFilters
    for_ask: bool = False


@dataclass(frozen=True)
class Candidate:
    """A chunk in a document the person may read. Integer ids stay inside the backend."""

    chunk_id: int
    chunk_public_id: UUID
    page: int
    document_id: int
    document_public_id: UUID
    title: str
    kind: str
    owner_public_id: UUID
    owner_name: str
    year: int
    sensitive: bool
    owner_ask_enabled: bool


@dataclass(frozen=True)
class Detail:
    """What a shown or offered chunk says, and where."""

    chunk_id: int
    document_id: int
    elements: Sequence[dict[str, Any]]
    headline: str


def _document_date() -> ColumnElement[date]:
    return func.coalesce(document.c.doc_date, cast(document.c.added_at, Date))


def _tagged(name: str | ColumnElement[str]) -> ColumnElement[bool]:
    return exists(
        select(document_tag.c.tag_id)
        .join(tag, tag.c.id == document_tag.c.tag_id)
        .where(document_tag.c.document_id == document.c.id, func.lower(tag.c.name) == name)
        .correlate(document)
    )


def _filter_clauses(person_id: int, filters: SearchFilters) -> list[ColumnElement[bool]]:
    clauses: list[ColumnElement[bool]] = []
    if filters.scope == "mine":
        clauses.append(document.c.owner_id == person_id)
    elif filters.scope == "shared":
        clauses.append(document.c.owner_id != person_id)
    elif filters.scope == "family":
        clauses.append(document.c.visibility.in_(("family", "household")))
    if filters.tag:
        clauses.append(_tagged(func.lower(literal(filters.tag))))
    if filters.kind:
        clauses.append(
            exists(
                select(blob.c.id)
                .where(blob.c.id == document.c.current_blob_id, blob.c.kind == filters.kind)
                .correlate(document)
            )
        )
    if filters.owner:
        # Never correlated: the statement around it may join `person` for another document's owner.
        owner = select(person.c.id).where(person.c.public_id == filters.owner).correlate(None)
        clauses.append(document.c.owner_id == owner.scalar_subquery())
    if filters.date_from:
        clauses.append(_document_date() >= filters.date_from)
    if filters.date_to:
        clauses.append(_document_date() <= filters.date_to)
    if filters.document:
        clauses.append(document.c.public_id == filters.document)
    return clauses


def _ask_clauses(person_id: int) -> list[ColumnElement[bool]]:
    """What Ask never sends: sensitive documents, and those whose owner turned Ask off.

    A chunk belongs to content, not to a document: content the person also reads through a
    sensitive document is left out whichever document found it.
    """
    twin = document.alias("twin")
    twin_reader = doc_reader.alias("twin_reader")
    return [
        document.c.sensitive.is_(False),
        ~_tagged(SENSITIVE_TAG),
        ~exists(
            select(twin.c.id)
            .join(
                twin_reader,
                and_(twin_reader.c.document_id == twin.c.id, twin_reader.c.person_id == person_id),
            )
            .where(
                twin.c.current_blob_id == document.c.current_blob_id,
                twin.c.sensitive.is_(True),
                twin.c.deleted_at.is_(None),
            )
            .correlate(document)
        ),
        exists(
            select(person.c.id)
            .where(person.c.id == document.c.owner_id, person.c.ask_enabled.is_(True))
            .correlate(document)
        ),
        chunk.c.kind != "title",
    ]


def _readable(statement: Query, person_id: int) -> Query:
    """From ``chunk`` to the documents of it that the person may read."""
    return statement.join(
        document,
        and_(document.c.current_blob_id == chunk.c.blob_id, document.c.deleted_at.is_(None)),
    ).join(
        doc_reader,
        and_(doc_reader.c.document_id == document.c.id, doc_reader.c.person_id == person_id),
    )


def _where(statement: Query, reading: Reading) -> Query:
    clauses = _filter_clauses(reading.person_id, reading.filters)
    if reading.for_ask:
        clauses += _ask_clauses(reading.person_id)
    return statement.where(*clauses)


def _candidate_columns() -> Query:
    return select(
        chunk.c.id.label("chunk_id"),
        chunk.c.public_id.label("chunk_public_id"),
        func.coalesce(chunk.c.page_from, 1).label("page"),
        document.c.id.label("document_id"),
        document.c.public_id.label("document_public_id"),
        document.c.title,
        blob.c.kind,
        person.c.public_id.label("owner_public_id"),
        person.c.display_name.label("owner_name"),
        cast(func.extract("year", _document_date()), Integer).label("year"),
        (document.c.sensitive | _tagged(SENSITIVE_TAG)).label("sensitive"),
        person.c.ask_enabled.label("owner_ask_enabled"),
    )


def _described(statement: Query) -> Query:
    return statement.join(blob, blob.c.id == document.c.current_blob_id).join(
        person, person.c.id == document.c.owner_id
    )


def _words(q: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery("english", q)


def lexical_statement(reading: Reading, q: str, limit: int, *, window: int = RANK_WINDOW) -> Query:
    """Q-lex: ``ix_chunk_search`` (GIN), ``pk_doc_reader``, ``ix_document_current_blob_id``."""
    matches = _readable(
        select(chunk.c.id, chunk.c.search, document.c.id.label("document_id")).select_from(chunk),
        reading.person_id,
    ).where(chunk.c.search.bool_op("@@")(_words(q)))
    newest = _where(matches, reading).order_by(chunk.c.id.desc()).limit(window).subquery("newest")
    rank = func.ts_rank_cd(newest.c.search, _words(q), 32).label("rank")
    best = (
        select(newest.c.id, newest.c.document_id, rank)
        .order_by(rank.desc(), newest.c.id, newest.c.document_id)
        .limit(limit)
        .subquery("best")
    )
    joined = (
        _candidate_columns()
        .select_from(best)
        .join(chunk, chunk.c.id == best.c.id)
        .join(document, document.c.id == best.c.document_id)
    )
    # Joined again so that no statement that describes a document stands without doc_reader.
    joined = joined.join(
        doc_reader,
        and_(
            doc_reader.c.document_id == document.c.id,
            doc_reader.c.person_id == reading.person_id,
        ),
    )
    return _described(joined).order_by(best.c.rank.desc(), best.c.id, best.c.document_id)


def nearest_statement(reading: Reading, vector: Sequence[float], model: str, limit: int) -> Query:
    """Q-vec: ``ix_chunk_embedding_embedding``. Ordered by distance alone, so the index serves it.

    Vectors of another model cannot be compared with this one: only those of ``model`` are read.
    """
    wanted = bindparam("vector", list(vector), type_=VECTOR(EMBEDDING_DIM))
    distance = chunk_embedding.c.embedding.op("<=>", return_type=Float)(wanted)
    current = select(embed_model.c.id).where(embed_model.c.name == model).scalar_subquery()
    joined = _candidate_columns().select_from(chunk_embedding)
    joined = joined.join(chunk, chunk.c.id == chunk_embedding.c.chunk_id)
    return (
        _where(_described(_readable(joined, reading.person_id)), reading)
        .where(chunk_embedding.c.model_id == current)
        .order_by(distance)
        .limit(limit)
    )


def _ids(values: Sequence[int]) -> ColumnElement[Any]:
    return literal(list(values), ARRAY(BigInteger))


def details_statement(
    person_id: int,
    q: str,
    pairs: Sequence[tuple[int, int]],
    *,
    for_ask: bool = False,
) -> Query:
    """Q-detail: the chunks of one page of results, by ``pk_chunk`` and ``pk_doc_reader``.

    ``pairs`` are (chunk, document). A title chunk is shared by every document of the same
    content, so its headline is made from this document's own title.
    """
    body = case((chunk.c.kind == "title", document.c.title), else_=chunk.c.text)
    statement = _readable(
        select(
            chunk.c.id.label("chunk_id"),
            document.c.id.label("document_id"),
            chunk.c.elements,
            func.ts_headline("english", body, _words(q), _HEADLINE).label("headline"),
        ).select_from(chunk),
        person_id,
    ).where(
        chunk.c.id == func.any(_ids([c for c, _ in pairs])),
        document.c.id == func.any(_ids([d for _, d in pairs])),
    )
    return statement.where(*_ask_clauses(person_id)) if for_ask else statement


def tags_statement(person_id: int, document_ids: Sequence[int]) -> Query:
    """Q-facet-tags: ``pk_document_tag`` for all the candidates' documents at once."""
    return (
        select(document_tag.c.document_id, tag.c.name)
        .join(tag, tag.c.id == document_tag.c.tag_id)
        .join(
            doc_reader,
            and_(
                doc_reader.c.document_id == document_tag.c.document_id,
                doc_reader.c.person_id == person_id,
            ),
        )
        .where(document_tag.c.document_id == func.any(_ids(document_ids)))
    )


def ask_enabled_statement(person_id: int) -> Query:
    """Q-ask-enabled: ``pk_person``."""
    return select(person.c.ask_enabled).where(
        person.c.id == person_id, person.c.disabled_at.is_(None)
    )


def _setting(name: str, value: str) -> Query:
    """``SET LOCAL`` with a bound value: it ends with the transaction."""
    return select(func.set_config(name, value, True))


def _candidate(row: Row[Any]) -> Candidate:
    return Candidate(**row._asdict())


class SqlSearchRepo:
    """Each method is one short transaction: nothing is held while the language model runs."""

    def __init__(self, session: AsyncSession, *, statement_timeout_ms: int) -> None:
        self._session = session
        self._timeout = str(statement_timeout_ms)

    async def _rows(self, statement: Query, *settings: Query) -> Sequence[Row[Any]]:
        async with self._session.begin():
            await self._session.execute(_setting("statement_timeout", self._timeout))
            for setting in settings:
                await self._session.execute(setting)
            return (await self._session.execute(statement)).all()

    async def lexical(self, reading: Reading, q: str, limit: int) -> list[Candidate]:
        """Full-text matches, best first."""
        statement = lexical_statement(reading, q, limit)
        return [_candidate(row) for row in await self._rows(statement)]

    async def nearest(
        self, reading: Reading, vector: Sequence[float], model: str, limit: int
    ) -> list[Candidate]:
        """The chunks whose vectors are closest, closest first."""
        statement = nearest_statement(reading, vector, model, limit)
        # The permission join is selective: VectorChord filters before it reranks
        # (https://vchord.pgsty.com/docs/vchord/usage/filtering/).
        rows = await self._rows(statement, _setting("vchordrq.prefilter", "on"))
        return [_candidate(row) for row in rows]

    async def details(
        self, person_id: int, q: str, pairs: Sequence[tuple[int, int]], *, for_ask: bool
    ) -> list[Detail]:
        """Elements and headline of each (chunk, document) pair."""
        if not pairs:
            return []
        rows = await self._rows(details_statement(person_id, q, pairs, for_ask=for_ask))
        return [Detail(**row._asdict()) for row in rows]

    async def tags(self, person_id: int, document_ids: Sequence[int]) -> list[tuple[int, str]]:
        """(document, tag name) of the given documents."""
        if not document_ids:
            return []
        rows = await self._rows(tags_statement(person_id, document_ids))
        return [(row.document_id, row.name) for row in rows]

    async def ask_enabled(self, person_id: int) -> bool:
        """Whether this person may ask."""
        rows = await self._rows(ask_enabled_statement(person_id))
        return bool(rows) and bool(rows[0].ask_enabled)
