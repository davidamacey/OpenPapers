"""The classify stage's database, in memory."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from openpapers.pipeline.catalogue import Candidate, Holder, TagRules
from openpapers.repos.duplicates import Pair, Wanted


class MemoryCatalogue:
    def __init__(self) -> None:
        self.texts: dict[int, str] = {}
        self.held: list[Holder] = []
        self.tag_rules = TagRules([], frozenset())
        self.dates: dict[int, date] = {}
        self.tagged: list[tuple[int, int, bool]] = []
        self.others: list[Candidate] = []
        self.pairs: list[Pair] = []

    def text(self, blob_id: int) -> str:
        return self.texts.get(blob_id, "")

    def holders(self, blob_id: int) -> list[Holder]:
        return self.held

    def rules(self) -> TagRules:
        return self.tag_rules

    def set_date(self, document_id: int, day: date) -> None:
        self.dates[document_id] = day

    def tag(self, document_id: int, tag_id: int, *, attachments: bool) -> None:
        self.tagged.append((document_id, tag_id, attachments))

    def candidates(self, blob_id: int, wanted: Wanted) -> list[Candidate]:
        return self.others

    def replace_pairs(self, blob_id: int, pairs: Sequence[Pair]) -> None:
        self.pairs = list(pairs)
