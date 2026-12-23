"""An in-memory search repository for the service tests."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any
from uuid import UUID

from openpapers.repos.search import Candidate, Detail, Reading


def element(text: str, page: int = 1, top: float = 0.1) -> dict[str, Any]:
    return {"text": text, "page": page, "box": [0.1, top, 0.9, top + 0.05]}


def candidate(chunk: int, **changes: Any) -> Candidate:
    """A candidate of document 1, page 1; ``document`` is the short number of another one."""
    number = changes.pop("document", 1)
    made = Candidate(
        chunk_id=chunk,
        chunk_public_id=UUID(int=chunk),
        page=1,
        document_id=number,
        document_public_id=UUID(int=1000 + number),
        title="Boiler manual",
        kind="pdf",
        owner_public_id=UUID(int=1),
        owner_name="Sam",
        year=2026,
        sensitive=False,
        owner_ask_enabled=True,
    )
    return replace(made, **changes)


class FakeRepo:
    """Answers what it was given; elements are by chunk id."""

    def __init__(
        self,
        lexical: Sequence[Candidate] = (),
        nearest: Sequence[Candidate] = (),
        elements: dict[int, list[dict[str, Any]]] | None = None,
        *,
        may_ask: bool = True,
    ) -> None:
        self.found = list(lexical)
        self.near = list(nearest)
        self.elements = elements or {}
        self.may_ask = may_ask
        self.tag_rows: list[tuple[int, str]] = []
        self.detail_pairs: list[tuple[int, int]] = []

    async def lexical(self, reading: Reading, q: str, limit: int) -> list[Candidate]:
        return self.found[:limit]

    async def nearest(
        self, reading: Reading, vector: Sequence[float], model: str, limit: int
    ) -> list[Candidate]:
        return self.near[:limit]

    async def details(
        self, person_id: int, q: str, pairs: Sequence[tuple[int, int]], *, for_ask: bool
    ) -> list[Detail]:
        self.detail_pairs.extend(pairs)
        return [
            Detail(chunk, document, self.elements.get(chunk, []), "the \x02boiler\x03 is here")
            for chunk, document in pairs
        ]

    async def tags(self, person_id: int, document_ids: Sequence[int]) -> list[tuple[int, str]]:
        return [row for row in self.tag_rows if row[0] in document_ids]

    async def ask_enabled(self, person_id: int) -> bool:
        return self.may_ask
