"""A router whose routes are declared but not built: each answers 503 ``not_ready``.

A module replaces its ``stub_router`` call with real handlers when its service exists.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NoReturn

from fastapi import APIRouter

from ..errors import not_ready
from ..schemas.common import ErrorBody


def _unbuilt() -> Callable[[], None]:
    def handler() -> NoReturn:
        raise not_ready()

    return handler


def stub_router(area: str, routes: tuple[tuple[str, str, str], ...]) -> APIRouter:
    """The routes of one area as ``(method, path under /v1, operation name)``."""
    router = APIRouter(prefix="/v1", tags=[area], responses={503: {"model": ErrorBody}})
    for method, path, name in routes:
        router.add_api_route(
            path,
            _unbuilt(),
            methods=[method],
            name=name,
            operation_id=name,
            summary=name.replace("_", " ").capitalize(),
            response_model=None,
        )
    return router
