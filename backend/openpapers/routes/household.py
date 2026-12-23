"""The household's settings."""

from __future__ import annotations

from fastapi import APIRouter

from ..schemas import household as wire
from ..services import household
from .deps import REFUSALS, Db, Me

router = APIRouter(prefix="/v1", tags=["household"], responses=REFUSALS)


@router.get("/household-settings", operation_id="read_household_settings")
async def read_household_settings(actor: Me, db: Db) -> wire.HouseholdSettings:
    """What the household has set."""
    return await household.read(db)


@router.put("/household-settings", operation_id="change_household_settings")
async def change_household_settings(
    body: wire.HouseholdSettings, actor: Me, db: Db
) -> wire.HouseholdSettings:
    """Set whether the purge of the trash deletes originals. Admins only."""
    return await household.change(db, actor, body)
