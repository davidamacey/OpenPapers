"""The FastAPI application."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import __version__
from .errors import PapersError
from .routes import ROUTERS
from .schemas.common import ErrorBody
from .settings import Settings


async def _refused(_request: Request, raised: Exception) -> JSONResponse:
    # The handler is registered for this class alone.
    error = cast("PapersError", raised)
    headers = {} if error.retry_after is None else {"Retry-After": str(error.retry_after)}
    body = ErrorBody(code=error.code, message=error.message)
    return JSONResponse(body.model_dump(), status_code=error.status, headers=headers)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. The settings are read at start and a bad one stops the start."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.settings = settings or Settings()
        logging.basicConfig(
            level=app.state.settings.log_level,
            format="%(asctime)s %(levelname)s %(name)s %(message)s",
        )
        # httpx logs every request at INFO, addresses included.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        yield

    app = FastAPI(title="OpenPapers", version=__version__, lifespan=lifespan)
    app.add_exception_handler(PapersError, _refused)
    for router in ROUTERS:
        app.include_router(router)
    return app
