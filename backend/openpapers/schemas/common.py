"""Answers every area shares."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from ..errors import ErrorCode


class ErrorBody(BaseModel):
    """What every refused request answers."""

    code: ErrorCode
    message: str


class Health(BaseModel):
    """The process is up."""

    status: Literal["ok"] = "ok"


class PersonRef(BaseModel):
    """A person as others see them."""

    id: UUID
    name: str
