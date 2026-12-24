"""Where documents come from. Admins only."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from ..schemas import sources as wire
from ..services import sources
from .deps import REFUSALS, Db, Me, Store

router = APIRouter(prefix="/v1", tags=["sources"], responses=REFUSALS)


@router.get("/sources", operation_id="list_sources")
async def list_sources(actor: Me, db: Db) -> wire.SourceList:
    """Every folder and mailbox."""
    return await sources.list_sources(db, actor)


@router.post("/sources", operation_id="add_source", status_code=status.HTTP_201_CREATED)
async def add_source(body: wire.SourceIn, actor: Me, db: Db) -> wire.Source:
    """Add a folder below the mounted places."""
    return await sources.add_source(db, actor, body)


@router.patch("/sources/{source_id}", operation_id="change_source")
async def change_source(source_id: UUID, body: wire.SourceChange, actor: Me, db: Db) -> wire.Source:
    """Switch a source on or off, or change the visibility of what it brings."""
    return await sources.change_source(db, actor, source_id, body)


@router.post(
    "/sources/{source_id}/scan",
    operation_id="scan_source",
    status_code=status.HTTP_202_ACCEPTED,
)
async def scan_source(source_id: UUID, actor: Me, db: Db, resources: Store) -> None:
    """Ask the worker to scan or poll now."""
    await sources.scan_source(db, resources, actor, source_id)
