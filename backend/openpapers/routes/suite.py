"""The change feed the portal reads: service tokens with ``suite:feed`` only."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from ..auth.service_tokens import FEED_SCOPE, Caller
from ..schemas import suite as wire
from ..services import suite
from .deps import REFUSALS, Db, Store, program

router = APIRouter(prefix="/v1", tags=["suite"], responses=REFUSALS)

Feed = Annotated[Caller, Depends(program(FEED_SCOPE))]


@router.get("/suite/assets", operation_id="list_suite_assets")
async def list_suite_assets(
    _caller: Feed, db: Db, resources: Store, query: Annotated[wire.FeedQuery, Query()]
) -> wire.FeedPage:
    """The household's documents, oldest change first."""
    return await suite.list_assets(db, resources, query)


@router.get("/suite/assets/{asset_id}", operation_id="get_suite_asset")
async def get_suite_asset(asset_id: UUID, _caller: Feed, db: Db) -> wire.FeedAsset:
    """One document with its passages."""
    return await suite.get_asset(db, asset_id)


@router.get(
    "/suite/assets/{asset_id}/thumbnail",
    operation_id="get_suite_thumbnail",
    response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def get_suite_thumbnail(
    asset_id: UUID, _caller: Feed, db: Db, resources: Store
) -> FileResponse:
    """The first page as a small JPEG."""
    found = await suite.thumbnail(db, resources, asset_id)
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))


@router.get("/suite/deleted", operation_id="list_suite_deleted")
async def list_suite_deleted(
    _caller: Feed, db: Db, resources: Store, query: Annotated[wire.DeletedQuery, Query()]
) -> wire.DeletedPage:
    """Documents to forget, oldest change first."""
    return await suite.list_deleted(db, resources, query)
