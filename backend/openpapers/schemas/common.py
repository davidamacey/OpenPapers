"""Answers every area shares."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from ..errors import ErrorCode


class ErrorBody(BaseModel):
    """What every refused request answers."""

    code: ErrorCode
    message: str


class Health(BaseModel):
    """The process is up."""

    status: Literal["ok"] = "ok"
