"""Search on the wire (plan sections 12.3 and 14)."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .common import PersonRef
from .documents import BlobKind, Scope

# Left, top, right, bottom of a region, top-left origin, each 0 to 1 of the page.
Box = tuple[float, float, float, float]

MAX_QUERY = 500


class SearchFilters(BaseModel):
    """What narrows a search or a question."""

    model_config = ConfigDict(populate_by_name=True)

    scope: Scope = "all"
    tag: str | None = Field(default=None, max_length=100)
    kind: BlobKind | None = None
    owner: UUID | None = None
    date_from: date | None = Field(default=None, alias="from")
    date_to: date | None = Field(default=None, alias="to")
    document: UUID | None = None


class SearchParams(SearchFilters):
    """The query string of ``GET /v1/search``."""

    q: str = Field(min_length=1, max_length=MAX_QUERY)
    cursor: str | None = Field(default=None, max_length=1000)
    limit: int | None = Field(default=None, ge=1, le=100)


class DocumentRef(BaseModel):
    """The document a hit or a citation is in."""

    id: UUID
    title: str
    kind: BlobKind
    # The document's own date, and whose it is.
    doc_date: date | None
    owner: PersonRef


class SearchHit(BaseModel):
    """One page of one document that matches."""

    document: DocumentRef
    page: int
    chunk: UUID
    boxes: list[Box]
    snippet: str
    # Ranges of the matched words in ``snippet``, in code points.
    marks: list[tuple[int, int]]
    score: float


class FacetValue(BaseModel):
    """One value and how many matching documents have it."""

    value: str
    label: str
    count: int


class Facets(BaseModel):
    """Counts over the documents among the candidates."""

    kind: list[FacetValue]
    tag: list[FacetValue]
    year: list[FacetValue]
    owner: list[FacetValue]


class SearchOut(BaseModel):
    """One page of results."""

    hits: list[SearchHit]
    facets: Facets
    next_cursor: str | None = None
