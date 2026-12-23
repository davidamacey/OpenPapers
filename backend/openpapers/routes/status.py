"""Health, readiness and the pipeline's state."""

from __future__ import annotations

from fastapi import APIRouter

from ..schemas.common import ErrorBody, Health
from ._stub import stub_router
from .deps import Store

router = APIRouter(tags=["status"])


@router.get("/healthz")
def healthz() -> Health:
    """The process is up."""
    return Health()


@router.get("/readyz", responses={503: {"model": ErrorBody}})
async def readyz(resources: Store) -> Health:
    """503 until the database, Redis and the store answer."""
    await resources.check_ready()
    return Health()


router.include_router(stub_router("status", (("GET", "/status", "pipeline_status"),)))
