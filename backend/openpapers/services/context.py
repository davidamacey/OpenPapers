"""What a service needs about one request."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from ..resources import Resources
from .people import Actor


@dataclass(frozen=True)
class Context:
    """The session, the process's clients and who is asking."""

    db: AsyncSession
    resources: Resources
    actor: Actor


@dataclass(frozen=True)
class Paging:
    """The page a list request asks for."""

    cursor: str | None = None
    limit: int | None = None
