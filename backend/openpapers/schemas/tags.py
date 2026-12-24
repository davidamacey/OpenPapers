"""Tags, the rules that set them, and pairs of alike documents."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Algorithm = Literal["any", "all", "exact", "regex", "fuzzy"]
PairKind = Literal["duplicate", "version", "related"]
_COLOUR = r"^#[0-9a-fA-F]{6}$"


class Tag(BaseModel):
    """A label."""

    id: UUID
    name: str
    colour: str | None


class TagList(BaseModel):
    """Every tag, by name; a household holds few."""

    items: list[Tag]


class TagIn(BaseModel):
    """A new tag."""

    name: str = Field(min_length=1, max_length=100)
    colour: str | None = Field(default=None, pattern=_COLOUR)


class TagChange(BaseModel):
    """What may be changed; a field left out stays. ``colour: null`` removes the colour."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    colour: str | None = Field(default=None, pattern=_COLOUR)


class DocumentTagsIn(BaseModel):
    """The tags a document is to have, instead of those it has."""

    tag_ids: list[UUID] = Field(max_length=50)


class TagRule(BaseModel):
    """Words that set a tag on the documents that hold them."""

    id: UUID
    match: str
    algorithm: Algorithm
    tag_id: UUID
    enabled: bool


class TagRuleList(BaseModel):
    """Every rule, in the order made."""

    items: list[TagRule]


class TagRuleIn(BaseModel):
    """A new rule."""

    match: str = Field(min_length=1, max_length=200)
    algorithm: Algorithm
    tag_id: UUID
    enabled: bool = True


class TagRuleChange(BaseModel):
    """What may be changed; a field left out stays."""

    match: str | None = Field(default=None, min_length=1, max_length=200)
    algorithm: Algorithm | None = None
    tag_id: UUID | None = None
    enabled: bool | None = None


class YearList(BaseModel):
    """The years that hold documents, newest first."""

    years: list[int]


class PairSide(BaseModel):
    """One document of a pair."""

    id: UUID
    title: str
    doc_date: date | None
    added_at: datetime


class Duplicate(BaseModel):
    """Two documents that look alike."""

    id: UUID
    kind: PairKind
    score: float
    older: PairSide
    newer: PairSide
    # Whether this person may dismiss the pair or make the newer a version of the older.
    can_resolve: bool


class DuplicateList(BaseModel):
    """A page of pairs, newest found first."""

    items: list[Duplicate]
    next_cursor: str | None
