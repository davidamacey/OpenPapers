"""What ``classify`` reads and writes beside the blob itself: rules, documents and pairs.

Like ``records``, each method is one short transaction.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from ..repos import documents, duplicates, tags
from ..repos.duplicates import Pair, Wanted
from ..services.classify import Rule


@dataclass(frozen=True)
class Holder:
    """A document whose current content is the blob."""

    id: int
    title: str
    doc_date: date | None
    file_time: datetime | None


@dataclass(frozen=True)
class Candidate:
    """Another content worth comparing."""

    blob_id: int
    phash: int | None
    day: date | None
    text: str


@dataclass(frozen=True)
class TagRules:
    """The enabled rules, and which of their tags keeps a document from Ask."""

    rules: Sequence[Rule]
    sensitive: frozenset[int]


class Catalogue(Protocol):
    """The classify stage's view of the database."""

    def text(self, blob_id: int) -> str: ...
    def holders(self, blob_id: int) -> list[Holder]: ...
    def rules(self) -> TagRules: ...
    def set_date(self, document_id: int, day: date) -> None: ...
    def tag(self, document_id: int, tag_id: int, *, attachments: bool) -> None: ...
    def candidates(self, blob_id: int, wanted: Wanted) -> list[Candidate]: ...
    def replace_pairs(self, blob_id: int, pairs: Sequence[Pair]) -> None: ...


class SqlCatalogue:
    """:class:`Catalogue` over ``repos``."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def text(self, blob_id: int) -> str:
        with self._sessions.begin() as session:
            return duplicates.texts(session, [blob_id]).get(blob_id, "")

    def holders(self, blob_id: int) -> list[Holder]:
        with self._sessions.begin() as session:
            return [Holder(*row) for row in session.execute(tags.holders_statement(blob_id))]

    def rules(self) -> TagRules:
        with self._sessions.begin() as session:
            found = tags.enabled_rules(session)
        return TagRules(
            [Rule(match, algorithm, tag_id) for match, algorithm, tag_id, _ in found],
            frozenset(tag_id for _, _, tag_id, name in found if name.lower() == "sensitive"),
        )

    def set_date(self, document_id: int, day: date) -> None:
        with self._sessions.begin() as session:
            tags.set_date(session, document_id, day)

    def tag(self, document_id: int, tag_id: int, *, attachments: bool) -> None:
        wanted = documents.subtree_statement([document_id]) if attachments else [document_id]
        with self._sessions.begin() as session:
            tags.tag(session, wanted, tag_id)

    def candidates(self, blob_id: int, wanted: Wanted) -> list[Candidate]:
        with self._sessions.begin() as session:
            found = duplicates.candidates(session, blob_id, wanted)
        return [Candidate(*row) for row in found]

    def replace_pairs(self, blob_id: int, pairs: Sequence[Pair]) -> None:
        with self._sessions.begin() as session:
            duplicates.replace(session, blob_id, pairs)
