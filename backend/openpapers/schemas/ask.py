"""Ask on the wire (plan section 12.4): the request and the events of the answer's stream."""

from __future__ import annotations

from typing import ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from .search import MAX_QUERY, Box, DocumentRef, SearchFilters

AskErrorCode = Literal["llm_unavailable", "ask_disabled", "no_results", "not_ready"]


class AskIn(BaseModel):
    """A question, and what to look in."""

    q: str = Field(min_length=1, max_length=MAX_QUERY)
    filters: SearchFilters = Field(default_factory=SearchFilters)


class Offered(BaseModel):
    """A passage that was given to the model, under its number."""

    n: int
    document: DocumentRef
    page: int
    chunk: UUID


class CitationsEvent(BaseModel):
    """The passages offered, before the answer starts."""

    event: ClassVar[str] = "citations"
    citations: list[Offered]


class DeltaEvent(BaseModel):
    """More of the answer's text."""

    event: ClassVar[str] = "delta"
    text: str


class CiteEvent(BaseModel):
    """The answer cites passage ``n``: the regions on one page of its document."""

    event: ClassVar[str] = "cite"
    n: int
    document: UUID
    page: int
    boxes: list[Box]


class DoneEvent(BaseModel):
    """The answer is complete."""

    event: ClassVar[str] = "done"


class ErrorEvent(BaseModel):
    """The stream ends without a complete answer."""

    event: ClassVar[str] = "error"
    code: AskErrorCode


AskEvent = CitationsEvent | DeltaEvent | CiteEvent | DoneEvent | ErrorEvent
