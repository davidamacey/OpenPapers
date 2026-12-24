"""Every query of search and Ask (plan section 12.2).

Each query is built by a ``*_statement`` function, so the plan tests explain exactly what runs.
Every statement that reads a document joins ``doc_reader`` on the asking person and skips deleted
documents: permissions are part of the candidate queries, never applied afterwards.

The tables are those of plan section 9, named here with only the columns these queries read.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    ColumnElement,
    Date,
    Float,
    Integer,
    Row,
    Text,
    and_,
    bindparam,
    case,
    cast,
    func,
    literal,
    literal_column,
    select,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import (
    BM25_INDEX,
    EMBEDDING_DIM,
    Blob,
    Chunk,
    ChunkEmbedding,
    DocReader,
    Document,
    DocumentTag,
    EmbedModel,
    Person,
    Tag,
)
from ..schemas.search import SearchFilters
from . import Query
from .documents import ListFilter, library_filters, may_leave, tagged_sensitive

# Control characters around a match in a headline; they are turned into ranges, never sent.
MARK_START, MARK_STOP = "\x02", "\x03"
_HEADLINE = f'StartSel="{MARK_START}", StopSel="{MARK_STOP}", MaxWords=35, MinWords=15'
# How many of the best-scored chunks the BM25 index is asked for before the permission join: first
# REACH_START, then REACH_GROWTH times more while fewer than the limit are readable and the last
# widening found more, up to REACH_MAX. Asked through the joins instead, the planner guessed two
# words' matches at a few dozen and read every chunk of the readable documents (55 s at 2 M chunks).
REACH_START = 2_000
REACH_GROWTH = 8
REACH_MAX = 128_000
# Web search's operators: a quoted phrase, a word left out, ``or``. Plain words are ranked by BM25
# alone, the chunks with all of them first. Operators need the words' own match, which BM25 cannot
# give: each chunk's check costs about 0.2 ms, so those queries take the word index instead.
_OPERATORS = re.compile(r'["\-]|\bor\b', re.IGNORECASE)
# Matches of an operator query that are ranked: the newest. Ranking reads every match's tsvector,
# so a common word is bounded; the value measured in OpenSuite's index reader.
RANK_WINDOW = 10_000
# At PostgreSQL's 4 MB default the bitmap of a common word's matches goes lossy and every row of a
# lossy page is checked again: 2.3 s for 130 000 matches at 2 M chunks, 0.6 s at 64 MB
# (https://www.postgresql.org/docs/18/runtime-config-resource.html).
EXACT_SETTINGS = {"work_mem": "64MB"}
# Settings of the lexical transaction. pg_textsearch resolves its index and pushes the word filter
# into the ranked scan only for constant queries: a prepared statement's generic plan keeps the
# words as a parameter and falls back to filtering and sorting every match, so every execution is
# planned with its values. ``text @@ tsquery`` parses the text with the default configuration,
# which must be the index's (README "Boolean Filtering").
LEXICAL_SETTINGS = {
    "plan_cache_mode": "force_custom_plan",
    "default_text_search_config": "pg_catalog.english",
}
# The permission join is selective: VectorChord filters before it reranks
# (https://vchord.pgsty.com/docs/vchord/usage/filtering/).
NEAREST_SETTINGS = {"vchordrq.prefilter": "on"}


@dataclass(frozen=True)
class Reading:
    """Who is looking, in what, and whether the passages are for Ask."""

    person_id: int
    filters: SearchFilters
    for_ask: bool = False
    # For a program: only what may leave the house.
    outward: bool = False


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
    doc_date: date | None = None


@dataclass(frozen=True)
class Detail:
    """What a shown or offered chunk says, and where."""

    chunk_id: int
    document_id: int
    elements: Sequence[dict[str, Any]]
    headline: str


def _document_date() -> ColumnElement[date]:
    return func.coalesce(Document.doc_date, cast(Document.added_at, Date))


def _filter_clauses(person_id: int, filters: SearchFilters) -> list[ColumnElement[bool]]:
    """The library's own filters (scope, tag, kind, date), then owner and document."""
    wanted = ListFilter(
        filters.scope, "added", filters.tag, filters.kind, filters.date_from, filters.date_to
    )
    clauses = library_filters(person_id, wanted)
    if filters.owner:
        # Never correlated: the statement around it may join `person` for another document's owner.
        owner = select(Person.id).where(Person.public_id == filters.owner).correlate(None)
        clauses.append(Document.owner_id == owner.scalar_subquery())
    if filters.document:
        clauses.append(Document.public_id == filters.document)
    return clauses


def _ask_clauses(person_id: int) -> list[ColumnElement[bool]]:
    """What Ask never sends: what may not leave the house, and the title chunks."""
    return [*may_leave(person_id), Chunk.kind != "title"]


def _reader(person_id: int) -> ColumnElement[bool]:
    return and_(DocReader.document_id == Document.id, DocReader.person_id == person_id)


def _readable(statement: Query, person_id: int) -> Query:
    """From ``chunk`` to the documents of it that the person may read."""
    return (
        statement.join(
            Document,
            and_(Document.current_blob_id == Chunk.blob_id, Document.deleted_at.is_(None)),
        )
        .join(DocReader, _reader(person_id))
        .join(Blob, Blob.id == Document.current_blob_id)
    )


def _document_clauses(reading: Reading) -> list[ColumnElement[bool]]:
    """The reading's clauses on the document: filters, and what may not leave the house."""
    clauses = _filter_clauses(reading.person_id, reading.filters)
    if reading.for_ask or reading.outward:
        clauses += may_leave(reading.person_id)
    return clauses


def _where(statement: Query, reading: Reading) -> Query:
    clauses = _document_clauses(reading)
    if reading.for_ask:
        clauses.append(Chunk.kind != "title")
    return statement.where(*clauses)


def _candidate_columns() -> Query:
    return select(
        Chunk.id.label("chunk_id"),
        Chunk.public_id.label("chunk_public_id"),
        Chunk.page_from.label("page"),
        Document.id.label("document_id"),
        Document.public_id.label("document_public_id"),
        Document.title,
        Blob.kind,
        Person.public_id.label("owner_public_id"),
        Person.display_name.label("owner_name"),
        cast(func.extract("year", _document_date()), Integer).label("year"),
        (Document.sensitive | tagged_sensitive()).label("sensitive"),
        Person.ask_enabled.label("owner_ask_enabled"),
        Document.doc_date,
    )


def _words(q: str) -> ColumnElement[Any]:
    return func.websearch_to_tsquery("english", q)


# Above ``||``, so the indexed expression is printed in parentheses before ``<@>`` and ``@@``.
_BM25_PRECEDENCE = 100


def _bm25_text() -> ColumnElement[str]:
    """The indexed expression of ``ix_chunk_bm25``, as the index holds it."""
    return Chunk.heading.concat(literal_column("' '", Text)).concat(Chunk.text)


def next_reach(found: int, limit: int, reach: int, before: int) -> int | None:
    """How many chunks to ask the index for next, or None when the rows ``found`` are final.

    ``before`` is what the reach before this one found: no more after widening means the index
    has nothing more the person may read.
    """
    if found >= limit or found <= before or reach >= REACH_MAX:
        return None
    return min(reach * REACH_GROWTH, REACH_MAX)


def has_operators(q: str) -> bool:
    """Whether the words use web search's operators, which BM25's ranking does not express."""
    return bool(_OPERATORS.search(q))


def lexical_statement(reading: Reading, q: str, limit: int, *, reach: int = REACH_START) -> Query:
    """Q-lex: ``ix_chunk_bm25`` (pg_textsearch BM25), then ``pk_blob``,
    ``ix_document_current_blob_id`` and ``pk_doc_reader``. For plain words.

    The ``reach`` best-scored chunks come from the BM25 index alone, in a subquery with its own
    limit that the planner does not join into, so that the ordered scan serves them and the score
    is the index's own (pg_textsearch README, "Top-k queries"). In a CTE the score was computed
    again for every chunk, parsing its text: 0.4 s for 2 000 chunks against 9 ms. The documents
    the person may read filter them after. Run with ``LEXICAL_SETTINGS``.
    """
    body = _bm25_text()
    # The index by name, as SQL text: a bound name would leave the query unresolved at planning.
    index = literal_column(f"'{BM25_INDEX}'", Text)
    score = body.op("<@>", precedence=_BM25_PRECEDENCE, return_type=Float)(
        func.to_bm25query(q, index)
    )
    scoring = select(Chunk.id.label("id"), Chunk.blob_id, score.label("score"))
    if reading.for_ask:
        scoring = scoring.where(Chunk.kind != "title")
    # Ordered by the score alone, so the index gives the order and the limit stops the scan.
    top = scoring.order_by(score).limit(reach).subquery("top")
    best = (
        select(top.c.id, Document.id.label("document_id"), top.c.score)
        .select_from(top)
        .join(
            Document,
            and_(Document.current_blob_id == top.c.blob_id, Document.deleted_at.is_(None)),
        )
        .join(DocReader, _reader(reading.person_id))
        .join(Blob, Blob.id == Document.current_blob_id)
        .where(*_document_clauses(reading))
        # BM25 scores are negative, the best lowest; ties by id, so the order is the same each time.
        .order_by(top.c.score, top.c.id, Document.id)
        .limit(limit)
        .subquery("best")
    )
    # Joined to doc_reader again: no statement that describes a document stands without it.
    return (
        _candidate_columns()
        .select_from(best)
        .join(Chunk, Chunk.id == best.c.id)
        .join(Document, Document.id == best.c.document_id)
        .join(DocReader, _reader(reading.person_id))
        .join(Blob, Blob.id == Document.current_blob_id)
        .join(Person, Person.id == Document.owner_id)
        .order_by(best.c.score, best.c.id, best.c.document_id)
    )


def exact_statement(reading: Reading, q: str, limit: int, *, window: int = RANK_WINDOW) -> Query:
    """Q-lex-exact: ``ix_chunk_search`` (GIN), ``pk_doc_reader``, ``ix_document_current_blob_id``.
    For words with web search's operators (phrases, ``-word``, ``or``).

    The matches are a MATERIALIZED CTE, a fence the planner does not look through. Without it, for
    the newest matches of a common word it walked ``pk_chunk`` backward and tested most of the
    table, or read every chunk of the readable documents: 8 to 11 s at 2 M chunks. Run with
    ``EXACT_SETTINGS``.
    """
    found = select(Chunk.id, Chunk.blob_id).where(Chunk.search.bool_op("@@")(_words(q)))
    if reading.for_ask:
        found = found.where(Chunk.kind != "title")
    matched = found.cte("matched").prefix_with("MATERIALIZED")
    readable = (
        select(matched.c.id, Document.id.label("document_id"))
        .select_from(matched)
        .join(
            Document,
            and_(Document.current_blob_id == matched.c.blob_id, Document.deleted_at.is_(None)),
        )
        .join(DocReader, _reader(reading.person_id))
        .join(Blob, Blob.id == Document.current_blob_id)
        .where(*_document_clauses(reading))
    )
    newest = readable.order_by(matched.c.id.desc()).limit(window).subquery("newest")
    rank = func.ts_rank_cd(Chunk.search, _words(q), 32).label("rank")
    best = (
        select(newest.c.id, newest.c.document_id, rank)
        .select_from(newest)
        .join(Chunk, Chunk.id == newest.c.id)
        .order_by(rank.desc(), newest.c.id, newest.c.document_id)
        .limit(limit)
        .subquery("best")
    )
    # Joined to doc_reader again: no statement that describes a document stands without it.
    return (
        _candidate_columns()
        .select_from(best)
        .join(Chunk, Chunk.id == best.c.id)
        .join(Document, Document.id == best.c.document_id)
        .join(DocReader, _reader(reading.person_id))
        .join(Blob, Blob.id == Document.current_blob_id)
        .join(Person, Person.id == Document.owner_id)
        .order_by(best.c.rank.desc(), best.c.id, best.c.document_id)
    )


def nearest_statement(reading: Reading, vector: Sequence[float], model: str, limit: int) -> Query:
    """Q-vec: ``ix_chunk_embedding_embedding``. Ordered by distance alone, so the index serves it.

    Vectors of another model cannot be compared with this one: only those of ``model`` are read.
    """
    wanted = bindparam("vector", list(vector), type_=VECTOR(EMBEDDING_DIM))
    distance = ChunkEmbedding.embedding.op("<=>", return_type=Float)(wanted)
    current = select(EmbedModel.id).where(EmbedModel.name == model).scalar_subquery()
    joined = _candidate_columns().select_from(ChunkEmbedding)
    joined = _readable(
        joined.join(Chunk, Chunk.id == ChunkEmbedding.chunk_id), reading.person_id
    ).join(Person, Person.id == Document.owner_id)
    return (
        _where(joined, reading)
        .where(ChunkEmbedding.model_id == current)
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
    body = case((Chunk.kind == "title", Document.title), else_=Chunk.text)
    statement = _readable(
        select(
            Chunk.id.label("chunk_id"),
            Document.id.label("document_id"),
            Chunk.elements,
            func.ts_headline("english", body, _words(q), _HEADLINE).label("headline"),
        ).select_from(Chunk),
        person_id,
    ).where(
        Chunk.id == func.any(_ids([c for c, _ in pairs])),
        Document.id == func.any(_ids([d for _, d in pairs])),
    )
    return statement.where(*_ask_clauses(person_id)) if for_ask else statement


def tags_statement(person_id: int, document_ids: Sequence[int]) -> Query:
    """Q-facet-tags: ``pk_document_tag`` for all the candidates' documents at once."""
    return (
        select(DocumentTag.document_id, Tag.name)
        .join(Tag, Tag.id == DocumentTag.tag_id)
        .join(
            DocReader,
            and_(
                DocReader.document_id == DocumentTag.document_id,
                DocReader.person_id == person_id,
            ),
        )
        .where(DocumentTag.document_id == func.any(_ids(document_ids)))
    )


def set_local(settings: Mapping[str, str]) -> Query:
    """One statement that sets each setting until the transaction ends."""
    return select(*(func.set_config(name, value, True) for name, value in settings.items()))


def _candidate(row: Row[Any]) -> Candidate:
    return Candidate(**row._asdict())


class SqlSearchRepo:
    """Each method is one short transaction: nothing is held while the language model runs.

    The statement limit of 2 s is the engine's (``db_statement_timeout_ms``).
    """

    def __init__(self, session: AsyncSession, *, outward: bool = False) -> None:
        self._session = session
        self._outward = outward

    async def _rows(
        self, statement: Query, *, settings: Mapping[str, str] | None = None
    ) -> Sequence[Row[Any]]:
        try:
            if settings:
                # Until the transaction ends.
                await self._session.execute(set_local(settings))
            return (await self._session.execute(statement)).all()
        finally:
            # Reads only: the connection goes back to the pool.
            await self._session.rollback()

    async def lexical(self, reading: Reading, q: str, limit: int) -> list[Candidate]:
        """Full-text matches, best first."""
        reading = replace(reading, outward=self._outward)
        if has_operators(q):
            statement = exact_statement(reading, q, limit)
            return [_candidate(r) for r in await self._rows(statement, settings=EXACT_SETTINGS)]
        reach: int | None = REACH_START
        rows: Sequence[Row[Any]] = []
        # Before the first reach nothing was found, not even none.
        before = -1
        while reach is not None:
            statement = lexical_statement(reading, q, limit, reach=reach)
            rows = await self._rows(statement, settings=LEXICAL_SETTINGS)
            reach, before = next_reach(len(rows), limit, reach, before), len(rows)
        return [_candidate(row) for row in rows]

    async def nearest(
        self, reading: Reading, vector: Sequence[float], model: str, limit: int
    ) -> list[Candidate]:
        """The chunks whose vectors are closest, closest first."""
        reading = replace(reading, outward=self._outward)
        statement = nearest_statement(reading, vector, model, limit)
        return [_candidate(row) for row in await self._rows(statement, settings=NEAREST_SETTINGS)]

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
