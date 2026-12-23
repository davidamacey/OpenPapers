"""The page cursor: signed, bound to one person's one search, and a keyset."""

from __future__ import annotations

from pathlib import Path

import pytest
from search_fakes import FakeRepo, candidate

from openpapers.errors import PapersError
from openpapers.schemas.search import SearchParams
from openpapers.services.search import CursorError, SearchService
from openpapers.settings import Settings


def _service(tmp_path: Path, *, secret: str | None = "not-a-real-key") -> SearchService:
    found = [candidate(n, document=n) for n in range(1, 6)]
    settings = Settings(store_dir=tmp_path, cursor_secret=secret)
    return SearchService(FakeRepo(lexical=found), vectors=None, settings=settings)


async def test_the_pages_of_a_search_join_up_without_a_repeat(tmp_path: Path) -> None:
    service = _service(tmp_path)
    seen: list[int] = []
    cursor = None
    for _ in range(3):
        out = await service.search(7, SearchParams(q="boiler", limit=2, cursor=cursor))
        seen += [hit.document.id.int for hit in out.hits]
        cursor = out.next_cursor

    assert seen == [1001, 1002, 1003, 1004, 1005]
    assert cursor is None


@pytest.mark.parametrize(
    ("person", "q", "spoil"),
    [(7, "kettle", ""), (8, "boiler", ""), (7, "boiler", "x")],
    ids=["another search", "another person", "changed"],
)
async def test_a_cursor_that_is_not_this_searchs_is_refused(
    tmp_path: Path, person: int, q: str, spoil: str
) -> None:
    service = _service(tmp_path)
    out = await service.search(7, SearchParams(q="boiler", limit=2))
    assert out.next_cursor

    with pytest.raises(CursorError):
        await service.search(person, SearchParams(q=q, cursor=out.next_cursor + spoil))


async def test_without_a_cursor_secret_search_is_not_ready(tmp_path: Path) -> None:
    with pytest.raises(PapersError) as refused:
        await _service(tmp_path, secret=None).search(7, SearchParams(q="boiler", limit=2))

    assert refused.value.status == 503
