"""Questions answered from the person's documents."""

from __future__ import annotations

from collections.abc import AsyncIterable
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ..clients.anthropic_llm import AnthropicLlm
from ..schemas.ask import AskEvent, AskIn
from ..services.ask import AskService, AuditLog
from .deps import REFUSALS, Searcher, Store
from .search import Search

router = APIRouter(prefix="/v1", tags=["ask"], responses=REFUSALS)


def ask_service(request: Request, search: Search, resources: Store, actor: Searcher) -> AskService:
    """The service of one request, on the process's one model client."""
    llm: AnthropicLlm = request.app.state.llm
    audit = AuditLog(resources.sessions_db, actor.principal_id)
    return AskService(search, llm, audit, resources.settings)


@router.post(
    "/ask",
    operation_id="ask",
    response_class=EventSourceResponse,
    responses={200: {"model": AskEvent}},
)
async def ask(
    body: AskIn, actor: Searcher, service: Annotated[AskService, Depends(ask_service)]
) -> AsyncIterable[ServerSentEvent]:
    """The answer as server-sent events: citations, delta, cite, done or error."""
    async for event in service.ask(actor, body):
        yield ServerSentEvent(event=event.event, data=event)
