"""Search (plan section 12.3): two candidate lists, fused, grouped by document and page.

Provenance: the fusion, the signed cursor and the query vector cache are adapted from OpenSuite's
backend/opensuite/portal/search/ (commit b724b6f).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
from collections import Counter
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Protocol

from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from ..errors import PapersError
from ..repos.search import MARK_START, MARK_STOP, Candidate, Detail, Reading
from ..schemas.search import (
    Box,
    DocumentRef,
    Facets,
    FacetValue,
    SearchFilters,
    SearchHit,
    SearchOut,
    SearchParams,
)
from ..settings import Settings

log = logging.getLogger(__name__)

QUERY_VECTOR_TTL_S = 3600
# A page's score: its best chunk, a share of the others, never more than twice the best.
REST_WEIGHT = 0.25
CAP = 2.0
_CURSOR_VERSION = 1


class SearchRepo(Protocol):
    """What search reads; ``repos.search.SqlSearchRepo`` in the application."""

    async def lexical(self, reading: Reading, q: str, limit: int) -> list[Candidate]: ...

    async def nearest(
        self, reading: Reading, vector: Sequence[float], model: str, limit: int
    ) -> list[Candidate]: ...

    async def details(
        self, person_id: int, q: str, pairs: Sequence[tuple[int, int]], *, for_ask: bool
    ) -> list[Detail]: ...

    async def tags(self, person_id: int, document_ids: Sequence[int]) -> list[tuple[int, str]]: ...


class Embedder(Protocol):
    """A loaded embedding model. ``model_name`` is its ``embed_model.name``."""

    model_name: str

    async def embed_query(self, text: str) -> list[float]:
        """The vector of a search, computed off the event loop."""
        ...


class Vectors(Protocol):
    """Query vectors and the model they come from; ``QueryVectors`` in the application."""

    @property
    def model(self) -> str: ...

    async def vector(self, q: str) -> list[float] | None: ...


class QueryVectors:
    """The vector of a search, kept in Redis by the search's hash."""

    def __init__(self, redis: Redis, embedder: Embedder, *, revision: str) -> None:
        self._redis = redis
        self._embedder = embedder
        self._revision = revision

    @property
    def model(self) -> str:
        """Which stored vectors these can be compared with."""
        return self._embedder.model_name

    async def vector(self, q: str) -> list[float] | None:
        """The vector of ``q``, or None when the model failed: the words still find."""
        identity = f"{self.model}\0{self._revision}\0{q}"
        key = f"openpapers:qvec:{hashlib.sha256(identity.encode()).hexdigest()}"
        kept = None
        with suppress(RedisConnectionError, RedisTimeoutError):
            kept = await self._redis.get(key)
        if kept is not None:
            cached: list[float] = json.loads(kept)
            return cached
        try:
            vector = await self._embedder.embed_query(q)
        except (OSError, RuntimeError, ValueError) as error:
            log.warning("search is by words only: embedding failed (%s)", type(error).__name__)
            return None
        with suppress(RedisConnectionError, RedisTimeoutError):
            await self._redis.set(key, json.dumps(vector), ex=QUERY_VECTOR_TTL_S)
        return vector


@dataclass(frozen=True)
class Scored:
    """A chunk in a document, with its fused score."""

    candidate: Candidate
    score: float


@dataclass(frozen=True)
class PageHit:
    """A page of a document: its best chunk, and the score of all its chunks."""

    best: Candidate
    score: float

    @property
    def key(self) -> str:
        """Orders hits of equal score, the same on every request."""
        return f"{self.best.document_public_id}:{self.best.page:06d}"


def fuse(lexical: Sequence[Candidate], nearest: Sequence[Candidate], *, k: int) -> list[Scored]:
    """``score = sum(1 / (k + rank))`` over the lists, ranks from 1; best first."""
    scores: dict[tuple[int, int], float] = {}
    found: dict[tuple[int, int], Candidate] = {}
    for ranked in (lexical, nearest):
        for rank, candidate in enumerate(ranked, start=1):
            identity = (candidate.document_id, candidate.chunk_id)
            scores[identity] = scores.get(identity, 0.0) + 1 / (k + rank)
            found.setdefault(identity, candidate)
    return sorted(
        (Scored(found[identity], score) for identity, score in scores.items()),
        key=lambda s: (-s.score, s.candidate.document_id, s.candidate.chunk_id),
    )


def group(scored: Sequence[Scored]) -> list[PageHit]:
    """One hit per document and page, in order."""
    pages: dict[tuple[int, int], list[Scored]] = {}
    for entry in scored:
        pages.setdefault((entry.candidate.document_id, entry.candidate.page), []).append(entry)
    hits = []
    for entries in pages.values():
        best = max(entries, key=lambda e: e.score)
        rest = sum(e.score for e in entries) - best.score
        score = min(best.score + REST_WEIGHT * rest, CAP * best.score)
        hits.append(PageHit(best.candidate, score))
    return sorted(hits, key=lambda h: (-h.score, h.key))


class CursorError(Exception):
    """A cursor this server did not sign for this person's search."""


@dataclass(frozen=True)
class Position:
    """The last hit of a page, as the order sees it."""

    score: float
    key: str


def query_hash(person_id: int, q: str, filters: SearchFilters) -> str:
    """The same for the same person's same search, whatever the page."""
    narrowed = SearchFilters.model_dump(
        filters, mode="json", include=set(SearchFilters.model_fields)
    )
    canonical = json.dumps([person_id, q, narrowed], sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()[:32]


def _base64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _signature(secret: str, body: str) -> str:
    return _base64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())


def encode_cursor(secret: str, digest: str, position: Position) -> str:
    """``base64(payload).base64(HMAC-SHA256)``."""
    payload = {"v": _CURSOR_VERSION, "q": digest, "s": position.score, "k": position.key}
    body = _base64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_signature(secret, body)}"


def decode_cursor(secret: str, digest: str, cursor: str) -> Position:
    """The position of a cursor this server signed for this search.

    Raises:
        CursorError: anything else.
    """
    body, _, signature = cursor.partition(".")
    if not cursor.isascii() or not hmac.compare_digest(signature, _signature(secret, body)):
        raise CursorError
    # Signed by this server, so the shape is known; only the version and the search may differ.
    payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    if payload["v"] != _CURSOR_VERSION or payload["q"] != digest:
        raise CursorError
    return Position(payload["s"], payload["k"])


def parse_headline(headline: str) -> tuple[str, list[tuple[int, int]]]:
    """A headline's text and the character ranges between its marks."""
    text: list[str] = []
    marks: list[tuple[int, int]] = []
    opened: int | None = None
    for character in headline:
        if character == MARK_START:
            opened = len(text)
        elif character == MARK_STOP:
            if opened is not None:
                marks.append((opened, len(text)))
            opened = None
        else:
            text.append(character)
    return "".join(text), marks


def element_box(element: dict[str, Any]) -> Box:
    """An element's region, as the chunk stored it."""
    left, top, right, bottom = element["box"]
    return (left, top, right, bottom)


def document_ref(candidate: Candidate) -> DocumentRef:
    """What names a candidate's document on the wire."""
    return DocumentRef.model_validate(
        {"id": candidate.document_public_id, "title": candidate.title, "kind": candidate.kind}
    )


def _counted(values: Sequence[tuple[str, str]]) -> list[FacetValue]:
    """(value, label) per document, counted; most first, then by value."""
    counts = Counter(values)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [FacetValue(value=v, label=label, count=n) for (v, label), n in ordered]


def facets(candidates: Sequence[Candidate], tags: Sequence[tuple[int, str]]) -> Facets:
    """Counts of documents, not of chunks, over the whole candidate set."""
    documents = {c.document_id: c for c in candidates}.values()
    years = _counted([(str(c.year), str(c.year)) for c in documents])
    return Facets(
        kind=_counted([(c.kind, c.kind) for c in documents]),
        tag=_counted([(name, name) for _, name in tags]),
        year=sorted(years, key=lambda f: f.value, reverse=True),
        owner=_counted([(str(c.owner_public_id), c.owner_name) for c in documents]),
    )


class SearchService:
    """One per request, on that request's repository."""

    def __init__(self, repo: SearchRepo, vectors: Vectors | None, settings: Settings) -> None:
        self._repo = repo
        self._vectors = vectors
        self._settings = settings

    async def candidates(
        self, person_id: int, q: str, filters: SearchFilters, *, for_ask: bool = False
    ) -> list[Scored]:
        """The fused candidates, best first.

        Raises:
            PapersError: 503 when the database did not answer within its limits.
        """
        limit = self._settings.search_candidates
        reading = Reading(person_id, filters, for_ask)
        vector = await self._vectors.vector(q) if self._vectors else None
        try:
            lexical = await self._repo.lexical(reading, q, limit)
            nearest = (
                await self._repo.nearest(reading, vector, self._vectors.model, limit)
                if vector and self._vectors
                else []
            )
        except (OperationalError, PoolTimeoutError) as error:
            raise _unanswered(error) from None
        return fuse(lexical, nearest, k=self._settings.rrf_k)

    async def details(
        self, person_id: int, q: str, chosen: Sequence[Candidate], *, for_ask: bool = False
    ) -> dict[tuple[int, int], Detail]:
        """Elements and headlines of the chosen chunks, by (chunk, document)."""
        pairs = [(c.chunk_id, c.document_id) for c in chosen]
        try:
            found = await self._repo.details(person_id, q, pairs, for_ask=for_ask)
        except (OperationalError, PoolTimeoutError) as error:
            raise _unanswered(error) from None
        return {(d.chunk_id, d.document_id): d for d in found}

    async def search(self, person_id: int, params: SearchParams) -> SearchOut:
        """One page of hits.

        Raises:
            CursorError: the cursor is not this search's.
            PapersError: 503 without a cursor secret or a database.
        """
        secret = self._secret()
        q = params.q.replace("\0", "")
        digest = query_hash(person_id, q, params)
        after = decode_cursor(secret, digest, params.cursor) if params.cursor else None
        scored = await self.candidates(person_id, q, params)
        hits = group(scored)
        if after:
            hits = [h for h in hits if (-h.score, h.key) > (-after.score, after.key)]
        limit = params.limit or self._settings.page_size
        page = hits[:limit]
        next_cursor = None
        if len(hits) > limit:
            next_cursor = encode_cursor(secret, digest, Position(page[-1].score, page[-1].key))
        details = await self.details(person_id, q, [h.best for h in page])
        candidates = [s.candidate for s in scored]
        try:
            tags = await self._repo.tags(person_id, sorted({c.document_id for c in candidates}))
        except (OperationalError, PoolTimeoutError) as error:
            raise _unanswered(error) from None
        return SearchOut(
            hits=[
                _hit(h, details[identity])
                for h in page
                # Gone or no longer readable since the candidates were read: not shown.
                if (identity := (h.best.chunk_id, h.best.document_id)) in details
            ],
            facets=facets(candidates, tags),
            next_cursor=next_cursor,
        )

    def _secret(self) -> str:
        secret = self._settings.cursor_secret
        if secret is None:
            log.error("search has no cursor secret: secret cursor_secret is not set")
            raise PapersError(503, "not_ready", "Paging is not set up yet.")
        return secret.get_secret_value()


def _unanswered(error: Exception) -> PapersError:
    # The statement and its parameters hold the search words: only the error's class is logged.
    log.warning("search: the database did not answer (%s)", type(error).__name__)
    return PapersError(503, "not_ready", "Search did not answer in time.", retry_after=5)


def _hit(hit: PageHit, detail: Detail) -> SearchHit:
    snippet, marks = parse_headline(detail.headline)
    return SearchHit(
        document=document_ref(hit.best),
        page=hit.best.page,
        chunk=hit.best.chunk_public_id,
        boxes=[element_box(e) for e in detail.elements if e["page"] == hit.best.page],
        snippet=snippet,
        marks=marks,
        score=hit.score,
    )
