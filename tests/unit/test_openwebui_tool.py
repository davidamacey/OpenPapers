"""The Hearth tool against a fake OpenPapers API (respx).

The fake's search and document answers are built from the API's own wire models, so a changed
field breaks here. The page text answer has no model yet: its route is not built.
"""

from __future__ import annotations

import importlib.util
import json
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import httpx
import pytest
import respx

from conftest import ROOT
from openpapers.schemas.common import PersonRef
from openpapers.schemas.documents import Document
from openpapers.schemas.search import DocumentRef, Facets, SearchHit, SearchOut

PATH = ROOT / "integrations/openwebui/openpapers_tools.py"
API = "http://openpapers-api:8000"
TOKEN = "opst_test-only"
HOST = "papers.home.example"
DOC = UUID(int=1001)
CHUNK = UUID(int=7)
PERSON = str(UUID(int=42))
OTHER = str(UUID(int=43))
USER = {"id": "hearth-user-1"}


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("openpapers_tools", PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


module = _load()


class Events(list[dict[str, Any]]):
    def __bool__(self) -> bool:
        return True  # An emitter is there, also before its first event.

    async def __call__(self, event: dict[str, Any]) -> None:
        self.append(event)

    def citations(self) -> list[dict[str, Any]]:
        return [e["data"] for e in self if e["type"] == "citation"]


def hit(number: int = 1, *, page: int = 3, **changes: Any) -> SearchHit:
    values: dict[str, Any] = {
        "document": DocumentRef(
            id=UUID(int=1000 + number),
            title="Boiler manual",
            kind="pdf",
            doc_date=None,
            owner=PersonRef(id=UUID(int=7), name="Sam"),
        ),
        "page": page,
        "chunk": CHUNK,
        "boxes": [(0.1, 0.2, 0.6, 0.3), (0.2, 0.35, 0.9, 0.4)],
        "snippet": "bleed the radiator",
        "marks": [(0, 5)],
        "score": 1.0,
    }
    return SearchHit(**(values | changes))


def found(*hits: SearchHit, next_cursor: str | None = None) -> dict[str, Any]:
    empty = Facets(kind=[], tag=[], year=[], owner=[])
    out = SearchOut(hits=list(hits), facets=empty, next_cursor=next_cursor)
    return out.model_dump(mode="json")


def document(number: int = 1, **changes: Any) -> dict[str, Any]:
    added = datetime(2026, 2, 3, tzinfo=UTC)
    values: dict[str, Any] = {
        "id": UUID(int=1000 + number),
        "title": "Boiler manual",
        "kind": "pdf",
        "state": "ready",
        "page_count": 9,
        "visibility": "family",
        "doc_date": date(2025, 11, 4),
        "added_at": added,
        "owner": PersonRef(id=UUID(int=1), name="Sam"),
        "mine": False,
        "mime": "application/pdf",
        "size_bytes": 1,
        "filename": "boiler.pdf",
        "updated_at": added,
        "revision": 1,
        "sensitive": False,
        "can_edit": False,
        "can_manage": False,
        "has_sheet": False,
    }
    return Document(**(values | changes)).model_dump(mode="json")


def pages(*texts: str, first: int = 1) -> dict[str, Any]:
    return {"items": [{"page_no": first + i, "text": t} for i, t in enumerate(texts)]}


@pytest.fixture
def tool() -> Any:
    made = module.Tools()
    made.valves.token = TOKEN
    made.valves.public_host = HOST
    made.valves.people = json.dumps({USER["id"]: PERSON, "hearth-user-2": OTHER})
    return made


@pytest.fixture
def api() -> Iterator[respx.MockRouter]:
    with respx.mock(base_url=API, assert_all_called=False) as router:
        router.get("/v1/search", name="search").respond(json=found(hit()))
        router.get(f"/v1/documents/{DOC}", name="document").respond(json=document())
        router.get(f"/v1/documents/{DOC}/text", name="text").respond(json=pages("One", "Two"))
        yield router


async def search(tool: Any, **kwargs: Any) -> str:
    kwargs.setdefault("__user__", USER)
    result: str = await tool.search_documents(kwargs.pop("query", "radiator"), **kwargs)
    return result


async def read(tool: Any, document_arg: str = str(DOC), **kwargs: Any) -> str:
    kwargs.setdefault("__user__", USER)
    result: str = await tool.read_pages(document_arg, **kwargs)
    return result


@pytest.mark.parametrize(
    "user", [None, {}, {"id": "somebody-else"}], ids=["no user", "no id", "not mapped"]
)
async def test_an_unmapped_user_gets_one_sentence_and_nothing_is_asked(
    tool: Any, api: respx.MockRouter, user: dict[str, str] | None
) -> None:
    for text in (await search(tool, __user__=user), await read(tool, __user__=user)):
        assert text == module.UNMAPPED
        assert "ask the admin" in text
    assert not api.calls


@pytest.mark.parametrize("people", ["not json", "[1]", json.dumps({USER["id"]: "not-a-uuid"}), ""])
async def test_a_broken_people_map_asks_nothing(
    tool: Any, api: respx.MockRouter, people: str
) -> None:
    tool.valves.people = people
    assert "admin" in await search(tool)
    assert not api.calls


async def test_every_request_carries_the_token_and_the_persons_own_id(
    tool: Any, api: respx.MockRouter
) -> None:
    await search(tool)
    await read(tool)
    await search(tool, __user__={"id": "hearth-user-2"})
    sent = [c.request.headers for c in api.calls]
    assert {h["Authorization"] for h in sent} == {f"Bearer {TOKEN}"}
    assert [h["X-Suite-On-Behalf-Of"] for h in sent] == [PERSON] * 4 + [OTHER] * 2
    assert {c.request.method for c in api.calls} == {"GET"}


async def test_the_default_person_serves_a_user_without_an_entry(
    tool: Any, api: respx.MockRouter
) -> None:
    tool.valves.default_person = OTHER
    await search(tool, __user__={"id": "somebody-else"})
    assert api["search"].calls.last.request.headers["X-Suite-On-Behalf-Of"] == OTHER


def test_a_person_cannot_set_who_they_are() -> None:
    assert not hasattr(module.Tools, "UserValves")


async def test_a_passage_says_where_it_is_and_cites_its_link(
    tool: Any, api: respx.MockRouter
) -> None:
    events = Events()
    text = await search(tool, __event_emitter__=events)
    url = f"https://{HOST}/d/{DOC}?page=3&hl={CHUNK}&region=0.1,0.2,0.9,0.4"
    assert "[1] Boiler manual (p. 3, 2025-11-04, owner Sam)" in text
    assert '"bleed the radiator"' in text
    assert url in text
    assert str(DOC) in text
    assert module.UNTRUSTED in text
    assert [c["source"]["url"] for c in events.citations()] == [url]
    assert events.citations()[0]["metadata"][0]["source"] == url
    for secret in (TOKEN, PERSON):
        assert secret not in text
        assert secret not in json.dumps(events)


@pytest.mark.parametrize("host", ["", "papers.home.example/x", "https://papers.home.example"])
async def test_there_are_no_links_without_a_usable_public_host(
    tool: Any, api: respx.MockRouter, host: str
) -> None:
    tool.valves.public_host = host
    events = Events()
    text = await search(tool, __event_emitter__=events)
    assert "http" not in text
    assert module.NO_LINKS in text
    assert not events.citations()
    assert str(DOC) in text


async def test_a_passage_without_a_usable_box_links_by_chunk_only(
    tool: Any, api: respx.MockRouter
) -> None:
    api["search"].respond(json=found(hit(boxes=[])))
    assert f"?page=3&hl={CHUNK}\n" in await search(tool) + "\n"


async def test_the_filters_and_the_result_limit_are_sent(tool: Any, api: respx.MockRouter) -> None:
    tool.valves.max_results = 4
    api["search"].respond(json=found(hit(), next_cursor="more"))
    text = await search(
        tool, query="  the   boiler ", tag="house", date_from="2026-01-01", date_to="2026-02-01"
    )
    assert dict(api["search"].calls.last.request.url.params) == {
        "q": "the boiler",
        "limit": "4",
        "tag": "house",
        "from": "2026-01-01",
        "to": "2026-02-01",
    }
    assert "more results" in text


@pytest.mark.parametrize(
    "kwargs",
    [
        {"query": "  "},
        {"date_from": "last week"},
        {"date_from": "2026-02-01", "date_to": "2026-01-01"},
    ],
)
async def test_a_request_that_cannot_be_asked_is_not_sent(
    tool: Any, api: respx.MockRouter, kwargs: dict[str, str]
) -> None:
    assert (await search(tool, **kwargs)).endswith(".")
    assert not api.calls


async def test_a_sensitive_document_is_not_sent_to_the_chat(
    tool: Any, api: respx.MockRouter
) -> None:
    api["document"].respond(json=document(sensitive=True))
    events = Events()
    text = await search(tool, __event_emitter__=events)
    assert "bleed" not in text
    assert "Boiler" not in text
    assert not events.citations()
    assert module.SENSITIVE in text
    assert await read(tool) == module.SENSITIVE
    assert not api["text"].called


async def test_a_document_that_is_gone_is_left_out(tool: Any, api: respx.MockRouter) -> None:
    gone = UUID(int=1002)
    api["search"].respond(json=found(hit(2), hit(), hit(page=4)))
    api.get(f"/v1/documents/{gone}").respond(404, json={"code": "not_found", "message": "x"})
    text = await search(tool)
    assert "Passages found: 2." in text
    assert str(gone) not in text
    assert api["document"].call_count == 1


@pytest.mark.parametrize(
    ("answer", "sentence"),
    [
        (httpx.Response(401, json={"code": "signin_required"}), "token"),
        (httpx.Response(403, json={"code": "on_behalf_of_not_allowed"}), "admin"),
        (httpx.Response(400, json={"code": "on_behalf_of_invalid"}), "admin"),
        (httpx.Response(429, headers={"Retry-After": "9"}), "busy"),
        (httpx.Response(503, json={"code": "not_ready"}), "not ready"),
        (httpx.Response(500, text="Traceback: secret"), "error (500)"),
        (httpx.Response(302, headers={"Location": "/signin"}), "api_url"),
        (httpx.Response(200, text="<html>"), "api_url"),
        (httpx.ConnectError("refused"), "not answering"),
        (httpx.ReadTimeout("slow"), "too long"),
    ],
)
async def test_every_failure_is_one_friendly_sentence(
    tool: Any, api: respx.MockRouter, answer: httpx.Response | Exception, sentence: str
) -> None:
    api["search"].mock(side_effect=[answer])
    text = await search(tool)
    assert sentence in text
    assert "\n" not in text
    assert "secret" not in text
    assert TOKEN not in text


async def test_an_answer_over_two_megabytes_is_refused(tool: Any, api: respx.MockRouter) -> None:
    assert module.MAX_BYTES == 2 * 1024 * 1024
    body = found(hit(snippet="x" * module.MAX_BYTES))
    api["search"].respond(json=body)
    assert await search(tool) == module.TOO_BIG
    api["search"].respond(json=found(hit(snippet="x" * 1000)))
    assert "Passages found: 1." in await search(tool)


async def test_text_from_a_document_cannot_carry_links_or_markup(
    tool: Any, api: respx.MockRouter
) -> None:
    bad = "![a](https://evil.example/?q=1) <img src=x>"
    api["search"].respond(json=found(hit(snippet=bad)))
    api["document"].respond(json=document(title=bad, owner=PersonRef(id=DOC, name=bad)))
    api["text"].respond(json=pages(bad + "\n\nsee www.evil.example now"))
    events = Events()
    for text in (await search(tool, __event_emitter__=events), await read(tool)):
        assert "evil.example" not in text
        assert "![" not in text
        assert "<img" not in text
    assert "evil.example" not in json.dumps(events)


@pytest.mark.parametrize(
    ("asked", "first", "last", "cut"),
    [("", 1, 2, False), ("4", 4, 4, False), ("2-4", 2, 4, False), ("2-9", 2, 4, True)],
)
async def test_read_pages_reads_at_most_three_pages(
    tool: Any, api: respx.MockRouter, asked: str, first: int, last: int, cut: bool
) -> None:
    api["text"].respond(json=pages(*["lorem"] * 9, first=first))
    text = await (read(tool, pages=asked) if asked else read(tool))
    assert dict(api["text"].calls.last.request.url.params) == {
        "first": str(first),
        "last": str(last),
    }
    assert text.count("lorem") == last - first + 1
    assert (module.THREE_PAGES in text) is cut


@pytest.mark.parametrize("asked", ["0", "3-1", "one", "1,2", "-2"])
async def test_read_pages_refuses_a_page_range_it_cannot_read(
    tool: Any, api: respx.MockRouter, asked: str
) -> None:
    assert await read(tool, pages=asked) == module.BAD_PAGES
    assert not api.calls


async def test_read_pages_is_never_longer_than_12000_characters(
    tool: Any, api: respx.MockRouter
) -> None:
    api["text"].respond(json=pages("a " * 5000, "b " * 5000, "c " * 5000))
    api["document"].respond(json=document(title="T" * 500))
    text = await read(tool, pages="1-3")
    assert 11_000 < len(text) <= module.MAX_TEXT_CHARS == 12_000
    assert module.CUT in text
    assert text.endswith(module.UNTRUSTED)


async def test_read_pages_takes_a_link_and_cites_the_page(tool: Any, api: respx.MockRouter) -> None:
    events = Events()
    link = f"https://{HOST}/d/{DOC}?page=3&hl={CHUNK}"
    text = await read(tool, link, pages="2", __event_emitter__=events)
    assert "Boiler manual" in text
    assert "Page 2 of 9" in text
    assert [c["source"]["url"] for c in events.citations()] == [f"https://{HOST}/d/{DOC}?page=2"]


@pytest.mark.parametrize("named", ["the boiler manual", "../../v1/me", ""])
async def test_read_pages_needs_a_document_id(tool: Any, api: respx.MockRouter, named: str) -> None:
    assert await read(tool, named) == module.BAD_DOCUMENT
    assert not api.calls


async def test_read_pages_says_when_there_is_no_text(tool: Any, api: respx.MockRouter) -> None:
    api["text"].respond(json=pages("", "  "))
    assert "no text" in await read(tool)
    api["text"].respond(404, json={"detail": "Not Found"})
    assert await read(tool) == module.NO_PAGE_TEXT
    api["document"].respond(404, json={"code": "not_found"})
    assert await read(tool) == module.NOT_HERE


def test_the_valves_example_holds_placeholders_and_no_value() -> None:
    example = json.loads(PATH.with_suffix(".valves.json").read_text())
    assert set(example) == set(module.Tools.Valves.model_fields)
    assert example["token"] == "${OPENPAPERS_HEARTH_TOKEN}"
    assert example["people"] == "${OPENPAPERS_HEARTH_PEOPLE}"
    assert example["public_host"].startswith("${")
    assert example["default_person"] == ""
    valves = module.Tools.Valves(**example)
    assert (valves.api_url, valves.timeout_s, valves.max_results) == (API, 20, 8)


def test_the_token_is_a_password_field() -> None:
    token = module.Tools.Valves.model_json_schema()["properties"]["token"]
    assert token["input"] == {"type": "password"}
