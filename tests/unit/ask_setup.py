"""An Ask service on the in-memory repository and the fake Messages API."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

from search_fakes import FakeRepo

from openpapers.clients.anthropic_llm import AnthropicLlm
from openpapers.schemas.ask import AskEvent, AskIn
from openpapers.services.ask import AskService
from openpapers.services.people import Actor
from openpapers.services.search import SearchService
from openpapers.settings import Settings


class Audit:
    def __init__(self) -> None:
        self.cited: list[tuple[int, int]] = []

    async def ask_cited(self, person_id: int, document_id: int) -> None:
        self.cited.append((person_id, document_id))


@dataclass(frozen=True)
class Asking:
    """What a test varies about the question and who asks it."""

    q: str = "When is the boiler serviced?"
    audit: Audit = field(default_factory=Audit)
    may_ask: bool = True


async def ask(
    repo: FakeRepo, base_url: str, tmp_path: Path, asking: Asking | None = None
) -> list[AskEvent]:
    given = asking or Asking()
    settings = Settings(store_dir=tmp_path, anthropic_api_key="not-a-real-key")
    llm = AnthropicLlm(settings, base_url=base_url)
    search = SearchService(repo, None, settings)
    service = AskService(search, llm, given.audit, settings)
    actor = Actor(7, UUID(int=7), "Sam", None, "member", given.may_ask)
    try:
        return [event async for event in service.ask(actor, AskIn(q=given.q))]
    finally:
        await llm.aclose()
