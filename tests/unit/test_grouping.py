"""Hits by document and page, their scores, boxes, marks and facets."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from search_fakes import FakeRepo, candidate, element

from openpapers.schemas.search import SearchParams
from openpapers.services.search import Scored, SearchService, group
from openpapers.settings import Settings


def test_a_page_scores_its_best_chunk_and_a_quarter_of_the_rest() -> None:
    hits = group(
        [
            Scored(candidate(1, page=3), 0.4),
            Scored(candidate(2, page=3), 0.2),
            Scored(candidate(3, page=4), 0.45),
        ]
    )

    assert [(hit.best.chunk_id, hit.best.page) for hit in hits] == [(1, 3), (3, 4)]
    assert hits[0].score == pytest.approx(0.45)


def test_a_page_of_many_chunks_is_capped_at_twice_its_best() -> None:
    hits = group([Scored(candidate(n), 0.1) for n in range(1, 12)])

    assert hits[0].score == pytest.approx(0.2)


async def test_a_hit_carries_the_boxes_of_its_page_marks_and_facets(tmp_path: Path) -> None:
    repo = FakeRepo(
        lexical=[candidate(1, page=2), candidate(2, document=2, kind="image", year=2025)],
        elements={1: [element("a", page=2), element("b", page=3, top=0.5)]},
    )
    repo.tag_rows = [(1, "house"), (2, "house")]
    settings = Settings(store_dir=tmp_path, cursor_secret="not-a-real-key")
    service = SearchService(repo, vectors=None, settings=settings)

    out = await service.search(7, SearchParams(q="boiler"))

    first = next(hit for hit in out.hits if hit.chunk == UUID(int=1))
    assert first.page == 2
    assert first.boxes == [(0.1, 0.1, 0.9, 0.1 + 0.05)]
    assert first.snippet == "the boiler is here"
    assert first.marks == [(4, 10)]
    assert [(v.value, v.count) for v in out.facets.tag] == [("house", 2)]
    assert [(v.value, v.count) for v in out.facets.kind] == [("image", 1), ("pdf", 1)]
    assert [(v.value, v.count) for v in out.facets.year] == [("2026", 1), ("2025", 1)]
    assert [(v.label, v.count) for v in out.facets.owner] == [("Sam", 2)]
    assert out.next_cursor is None
