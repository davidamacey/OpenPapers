"""Health, readiness and the pipeline's state."""

from __future__ import annotations

from fastapi import APIRouter

from ..errors import not_ready
from ..schemas.common import ErrorBody, Health
from ._stub import stub_router

router = APIRouter(tags=["status"])


@router.get("/healthz")
def healthz() -> Health:
    """The process is up."""
    return Health()


@router.get("/readyz", responses={503: {"model": ErrorBody}})
def readyz() -> Health:
    """503 until the database, Redis and the store answer."""
    raise not_ready()


router.include_router(stub_router("status", (("GET", "/status", "pipeline_status"),)))
