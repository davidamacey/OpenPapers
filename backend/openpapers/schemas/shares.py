"""Who else may read a document."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from .common import PersonRef

TeamKey = Literal["family", "kids"]
Permission = Literal["view", "edit"]


class Share(BaseModel):
    """One grantee: a person or a team."""

    person: PersonRef | None
    team: TeamKey | None
    permission: Permission
    created_at: datetime


class ShareList(BaseModel):
    """A document's shares, and the household to share with."""

    items: list[Share]
    people: list[PersonRef]


class ShareIn(BaseModel):
    """Share with exactly one person or one team."""

    person_id: UUID | None = None
    team: TeamKey | None = None
    permission: Permission = "view"
