"""Signing in and the signed-in person."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr

Role = Literal["admin", "member", "child"]


class SessionIn(BaseModel):
    """A local account's name and password."""

    login: str = Field(min_length=1, max_length=64)
    password: SecretStr = Field(min_length=1, max_length=256)


class SessionOut(BaseModel):
    """The token the web keeps in its cookie."""

    token: str
    expires_at: datetime


class Me(BaseModel):
    """The signed-in person."""

    id: UUID
    name: str
    email: str | None
    role: Role
    ask_enabled: bool
