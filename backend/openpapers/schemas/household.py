"""``/v1/household-settings``: what an admin sets for the whole household."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HouseholdSettings(BaseModel):
    """The household's settings, as read and as written."""

    # Strict: this one deletes files, so only a plain true or false sets it.
    purge_originals: bool = Field(
        strict=True,
        description="Whether the purge of the trash also deletes the stored original files.",
    )
