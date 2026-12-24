"""The household's settings. Everybody signed in may read them, because they say what becomes of
their trash; an admin changes them."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import forbidden
from ..repos import household
from ..schemas.household import HouseholdSettings
from .people import Actor

log = logging.getLogger(__name__)


async def read(db: AsyncSession) -> HouseholdSettings:
    """The settings as they are."""
    return HouseholdSettings(purge_originals=await db.run_sync(household.purge_originals))


async def change(db: AsyncSession, actor: Actor, wanted: HouseholdSettings) -> HouseholdSettings:
    """Set them; admins only."""
    if not actor.is_admin:
        raise forbidden()
    await db.run_sync(
        lambda session: household.set_purge_originals(session, wanted.purge_originals, actor.id)
    )
    await db.commit()
    # The audit log has no action for this; the row keeps who and when.
    log.info("the household settings were changed")
    return wanted
