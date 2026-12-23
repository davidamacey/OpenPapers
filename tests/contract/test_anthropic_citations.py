"""The Anthropic client against the fake: streamed citations, errors and time limits.

Provenance of the shapes: see tests/fakes/anthropic.py.
"""

from __future__ import annotations

import socket
from contextlib import aclosing
from pathlib import Path
from typing import Any

import pytest

from openpapers.clients.anthropic_llm import (
    AnthropicLlm,
    Citation,
    LlmUnavailableError,
    TextDelta,
)
from openpapers.settings import Settings
from tests.fakes.anthropic import Cite, FakeAnthropic, Say

CONTENT: list[Any] = [
    {
        "type": "search_result",
        "source": "/d/x?page=1",
        "title": "T, p. 1",
        "content": [{"type": "text", "text": "a"}, {"type": "text", "text": "b"}],
        "citations": {"enabled": True},
    },
    {"type": "text", "text": "q"},
]


async def _answer(settings: Settings, url: str) -> list[TextDelta | Citation]:
    llm = AnthropicLlm(settings, base_url=url)
    try:
        async with aclosing(llm.answer("system", CONTENT)) as parts:
            return [part async for part in parts]
    finally:
        await llm.aclose()


def _settings(tmp_path: Path, **given: Any) -> Settings:
    return Settings(store_dir=tmp_path, anthropic_api_key="not-a-real-key", **given)


async def test_text_and_citations_arrive_from_the_stream(tmp_path: Path) -> None:
    with FakeAnthropic() as fake:
        fake.script.answer = [Say("One. "), Say("Two.", (Cite(0, 1, 2),))]
        parts = await _answer(_settings(tmp_path), fake.url)

    assert parts == [TextDelta("One. "), Citation(0, 1, 2), TextDelta("Two.")]


@pytest.mark.parametrize(("status", "stop_reason"), [(500, "end_turn"), (200, "refusal")])
async def test_a_failure_or_a_refusal_is_unavailable(
    tmp_path: Path, status: int, stop_reason: str
) -> None:
    with FakeAnthropic() as fake:
        fake.script.status = status
        fake.script.stop_reason = stop_reason
        with pytest.raises(LlmUnavailableError):
            await _answer(_settings(tmp_path), fake.url)


async def test_a_server_that_says_nothing_hits_the_first_token_limit(tmp_path: Path) -> None:
    with socket.create_server(("127.0.0.1", 0)) as silent:
        url = f"http://127.0.0.1:{silent.getsockname()[1]}"
        with pytest.raises(LlmUnavailableError):
            await _answer(_settings(tmp_path, llm_first_token_timeout_s=0.2), url)


async def test_without_a_key_nothing_is_sent(tmp_path: Path) -> None:
    with FakeAnthropic() as fake, pytest.raises(LlmUnavailableError):
        await _answer(Settings(store_dir=tmp_path), fake.url)

    assert not fake.script.requests
