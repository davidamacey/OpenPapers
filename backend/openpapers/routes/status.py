"""Health, readiness and the pipeline's state."""

from __future__ import annotations

from fastapi import APIRouter

from ..schemas.common import ErrorBody, Health
from ..schemas.status import Status
from ..services.status import pipeline_status as read_status
from .deps import REFUSALS, Db, Me, Store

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


@router.get("/v1/status", operation_id="pipeline_status", responses=REFUSALS)
async def pipeline_status(actor: Me, db: Db) -> Status:
    """What the pipeline is doing: counts and error codes."""
    return Status.model_validate(await read_status(db), from_attributes=True)
