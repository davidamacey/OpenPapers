"""Claude, through the Anthropic SDK: the model that answers Ask.

Provenance: adapted from OpenSuite's backend/opensuite/portal/ask/anthropic_llm.py (commit
b724b6f): one request of search result blocks in place of a chat, and its citations are yielded.
Shapes: https://platform.claude.com/docs/en/build-with-claude/search-results and
https://platform.claude.com/docs/en/build-with-claude/citations (``citations_delta``).

``ANTHROPIC_BASE_URL``, which the SDK reads, points a test stack at its fake.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack
from dataclasses import dataclass

import anthropic
import httpx2
from anthropic.types import SearchResultBlockParam, TextBlockParam

from ..settings import Settings

log = logging.getLogger(__name__)

# Thinking counts toward this; the prompt asks for a brief answer.
MAX_TOKENS = 16000
CONNECT_TIMEOUT_S = 3.0
# The SDK retries what is worth retrying; the first-token and total limits bound the retries too.
MAX_RETRIES = 2

PromptBlock = SearchResultBlockParam | TextBlockParam


class LlmUnavailableError(Exception):
    """No answer, or not a whole one. The text is a few words that are safe to log."""


@dataclass(frozen=True)
class TextDelta:
    """More of the answer."""

    text: str


@dataclass(frozen=True)
class Citation:
    """The answer draws on blocks ``[start, end)`` of the search result at ``index``."""

    index: int
    start: int
    end: int


def _reason(error: Exception) -> str:
    """A few words for the log; an API's message could repeat the question."""
    match error:
        case anthropic.AuthenticationError() | anthropic.PermissionDeniedError():
            return "key refused"
        case anthropic.RateLimitError():
            return "rate limited"
        case anthropic.APIStatusError():
            return f"status {error.status_code}"
        case _:
            return type(error).__name__


class AnthropicLlm:
    """One per process: it holds the connection pool and the limit on questions at once."""

    def __init__(self, settings: Settings, *, base_url: str | None = None) -> None:
        key = settings.anthropic_api_key
        self._settings = settings
        self._slots = asyncio.Semaphore(settings.ask_concurrency)
        self._client = (
            anthropic.AsyncAnthropic(
                api_key=key.get_secret_value(),
                base_url=base_url,
                timeout=anthropic.Timeout(settings.llm_timeout_s, connect=CONNECT_TIMEOUT_S),
                max_retries=MAX_RETRIES,
            )
            if key
            else None
        )
        # At DEBUG the SDK logs whole request bodies: the question and the documents' text.
        logging.getLogger("anthropic").setLevel(logging.INFO)
        if key is None:
            log.warning("Ask has no answering model: secret anthropic_api_key is not set")

    async def answer(
        self, system: str, content: list[PromptBlock]
    ) -> AsyncGenerator[TextDelta | Citation]:
        """Text and citations as they come, within the first-token and total time limits.

        Waiting for a free slot counts toward the first-token limit. Close the generator to
        give the slot back.

        Raises:
            LlmUnavailableError: no key, an error, a time limit or a refusal.
        """
        if self._client is None:
            raise LlmUnavailableError("no key")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._settings.llm_timeout_s
        first = min(deadline, loop.time() + self._settings.llm_first_token_timeout_s)
        request = self._client.messages.stream(
            model=self._settings.llm_model,
            max_tokens=MAX_TOKENS,
            system=system,
            messages=[{"role": "user", "content": content}],
        )
        try:
            async with AsyncExitStack() as closing:
                # No timeout block may span a yield: each wait gets its own.
                async with asyncio.timeout_at(first):
                    await self._slots.acquire()
                    closing.callback(self._slots.release)
                    stream = await closing.enter_async_context(request)
                events = aiter(stream)
                started = False
                while True:
                    async with asyncio.timeout_at(deadline if started else first):
                        event = await anext(events, None)
                    if event is None:
                        break
                    # A block of thinking also shows that the model has started.
                    started = started or event.type == "content_block_start"
                    if event.type != "content_block_delta":
                        continue
                    if event.delta.type == "text_delta":
                        yield TextDelta(event.delta.text)
                    elif (
                        event.delta.type == "citations_delta"
                        and event.delta.citation.type == "search_result_location"
                    ):
                        cited = event.delta.citation
                        yield Citation(
                            cited.search_result_index,
                            cited.start_block_index,
                            cited.end_block_index,
                        )
                final = await stream.get_final_message()
        except (anthropic.AnthropicError, httpx2.HTTPError, TimeoutError, ValueError) as error:
            reason = _reason(error)
            log.warning("language model failed (%s)", reason)
            raise LlmUnavailableError(reason) from None
        if final.stop_reason == "refusal":
            log.info("language model declined a question")
            raise LlmUnavailableError("refused")

    async def aclose(self) -> None:
        """Close the HTTP client."""
        if self._client is not None:
            await self._client.close()
