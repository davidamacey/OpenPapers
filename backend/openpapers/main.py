"""The FastAPI application."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from typing import cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import TimeoutError as PoolTimeout

from . import __version__
from .auth import gate
from .clients import backends
from .clients.anthropic_llm import AnthropicLlm
from .errors import PapersError, bad_request, busy
from .resources import Resources, build_resources
from .routes import ROUTERS
from .schemas.common import ErrorBody
from .services.search import QueryVectors
from .settings import Settings

log = logging.getLogger(__name__)


async def _query_vectors(resources: Resources) -> QueryVectors | None:
    # Loading reads the weights and takes seconds: once, off the event loop.
    try:
        embedder = await asyncio.to_thread(backends.embedder, resources.settings)
    except (OSError, RuntimeError, ValueError) as error:
        # The type alone: the message names folders.
        log.warning("search is by words only: no embedding model (%s)", type(error).__name__)
        return None
    return QueryVectors(resources.redis, embedder)


def _answer(error: PapersError) -> JSONResponse:
    headers = {} if error.retry_after is None else {"Retry-After": str(error.retry_after)}
    body = ErrorBody(code=error.code, message=error.message)
    return JSONResponse(
        {**body.model_dump(), **error.extra}, status_code=error.status, headers=headers
    )


async def _refused(_request: Request, raised: Exception) -> JSONResponse:
    # The handler is registered for this class alone.
    return _answer(cast("PapersError", raised))


async def _invalid(_request: Request, _raised: Exception) -> JSONResponse:
    # The details quote the input, which may be a password or a search: none of it is returned.
    return _answer(bad_request())


async def _no_connection(_request: Request, _raised: Exception) -> JSONResponse:
    return _answer(busy())


def create_app(settings: Settings | None = None, resources: Resources | None = None) -> FastAPI:
    """Build the application. The settings are read at start and a bad one stops the start.

    ``resources`` replaces the real clients (the tests).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = resources.settings if resources else settings or Settings()
        logging.basicConfig(
            level=app.state.settings.log_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        # httpx logs every request at INFO, addresses included.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        # Query strings hold search words; this holds however the server was started.
        logging.getLogger("uvicorn.access").disabled = True
        # Refuses the start of a gate set up without its locks.
        current = app.state.settings
        app.state.gate_secret = gate.load_secret(current) if current.auth == "gate" else None
        app.state.llm = AnthropicLlm(app.state.settings)
        try:
            made = nullcontext(resources) if resources else build_resources(app.state.settings)
            async with made as built:
                app.state.resources = built
                app.state.vectors = await _query_vectors(built)
                yield
        finally:
            await app.state.llm.aclose()

    app = FastAPI(title="OpenPapers", version=__version__, lifespan=lifespan)
    app.add_exception_handler(PapersError, _refused)
    app.add_exception_handler(RequestValidationError, _invalid)
    app.add_exception_handler(PoolTimeout, _no_connection)
    for router in ROUTERS:
        app.include_router(router)
    return app
