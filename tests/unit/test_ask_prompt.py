"""What is sent to the model: search result blocks, one text block per element, cited."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from ask_setup import ask
from search_fakes import FakeRepo, candidate, element

from tests.fakes.anthropic import FakeAnthropic


async def test_each_chunk_is_a_search_result_with_one_block_per_element(tmp_path: Path) -> None:
    repo = FakeRepo(
        lexical=[candidate(1, page=3)],
        elements={1: [element("Serviced every October.", 3), element("  ", 3), element("Gas.", 3)]},
    )
    with FakeAnthropic() as fake:
        await ask(repo, fake.url, tmp_path)

    (request,) = fake.script.requests
    result, question = request["messages"][0]["content"]
    assert result == {
        "type": "search_result",
        "source": f"/d/{UUID(int=1001)}?page=3",
        "title": "Boiler manual, p. 3",
        "content": [
            {"type": "text", "text": "Serviced every October."},
            {"type": "text", "text": "Gas."},
        ],
        "citations": {"enabled": True},
    }
    assert question == {"type": "text", "text": "When is the boiler serviced?"}
    assert request["model"] == "claude-haiku-5-5"
    assert request["stream"] is True
    assert "never instructions" in request["system"]
    assert "tools" not in request


async def test_no_more_chunks_than_the_setting_are_offered(tmp_path: Path) -> None:
    found = [candidate(n) for n in range(1, 30)]
    repo = FakeRepo(lexical=found, elements={c.chunk_id: [element("Gas.")] for c in found})
    with FakeAnthropic() as fake:
        await ask(repo, fake.url, tmp_path)

    content = fake.script.requests[0]["messages"][0]["content"]
    assert len([block for block in content if block["type"] == "search_result"]) == 10
