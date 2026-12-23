"""An Ask service on the in-memory repository and the fake Messages API."""

from __future__ import annotations

from pathlib import Path

from search_fakes import FakeRepo

from openpapers.clients.anthropic_llm import AnthropicLlm
from openpapers.schemas.ask import AskEvent, AskIn
from openpapers.services.ask import AskService
from openpapers.services.search import SearchService
from openpapers.settings import Settings


class Audit:
    def __init__(self) -> None:
        self.cited: list[tuple[int, int]] = []

    async def ask_cited(self, person_id: int, document_id: int) -> None:
        self.cited.append((person_id, document_id))


async def ask(
    repo: FakeRepo,
    base_url: str,
    tmp_path: Path,
    *,
    q: str = "When is the boiler serviced?",
    audit: Audit | None = None,
) -> list[AskEvent]:
    settings = Settings(store_dir=tmp_path, anthropic_api_key="not-a-real-key")
    llm = AnthropicLlm(settings, base_url=base_url)
    search = SearchService(repo, vectors=None, settings=settings)
    service = AskService(search, repo, llm, audit or Audit(), settings)
    try:
        return [event async for event in service.ask(7, AskIn(q=q))]
    finally:
        await llm.aclose()
