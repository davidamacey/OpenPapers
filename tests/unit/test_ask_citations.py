"""A citation of the model becomes a document, a page and the elements' boxes."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from ask_setup import Asking, Audit, ask
from search_fakes import FakeRepo, candidate, element

from openpapers.schemas.ask import CiteEvent, DoneEvent, ErrorEvent
from tests.fakes.anthropic import Cite, FakeAnthropic, Say


def _repo() -> FakeRepo:
    return FakeRepo(
        lexical=[candidate(1), candidate(2, document=2, page=4)],
        elements={
            1: [element("Intro.")],
            2: [
                element("Heading", 4, 0.1),
                element("", 4, 0.2),
                element("Total 42.", 4, 0.3),
                element("Due in May.", 4, 0.4),
            ],
        },
    )


async def test_result_2_blocks_1_to_2_maps_to_those_two_elements_boxes(tmp_path: Path) -> None:
    audit = Audit()
    with FakeAnthropic() as fake:
        # Blocks 1 and 2 of the second result: the empty element is not a block.
        fake.script.answer = [Say("It is 42.", (Cite(1, 1, 3),))]
        events = await ask(_repo(), fake.url, tmp_path, Asking(audit=audit))

    (cite,) = [event for event in events if isinstance(event, CiteEvent)]
    assert (cite.n, cite.document, cite.page) == (2, UUID(int=1002), 4)
    assert cite.boxes == [(0.1, 0.3, 0.9, 0.3 + 0.05), (0.1, 0.4, 0.9, 0.4 + 0.05)]
    assert audit.cited == [(7, 2)]
    assert isinstance(events[-1], DoneEvent)


async def test_a_citation_across_a_page_break_is_one_cite_per_page(tmp_path: Path) -> None:
    repo = FakeRepo(
        lexical=[candidate(1)],
        elements={1: [element("end of one", 1, 0.9), element("start of two", 2, 0.1)]},
    )
    audit = Audit()
    with FakeAnthropic() as fake:
        fake.script.answer = [Say("Both.", (Cite(0, 0, 2),)), Say("Again.", (Cite(0, 0, 1),))]
        events = await ask(repo, fake.url, tmp_path, Asking(audit=audit))

    cites = [event for event in events if isinstance(event, CiteEvent)]
    assert [(cite.page, len(cite.boxes)) for cite in cites] == [(1, 1), (2, 1), (1, 1)]
    assert audit.cited == [(7, 1)]


async def test_a_citation_of_something_that_was_not_offered_is_dropped(tmp_path: Path) -> None:
    with FakeAnthropic() as fake:
        fake.script.answer = [Say("No.", (Cite(9, 0, 1), Cite(0, 5, 6)))]
        events = await ask(_repo(), fake.url, tmp_path)

    assert not [event for event in events if isinstance(event, CiteEvent | ErrorEvent)]
