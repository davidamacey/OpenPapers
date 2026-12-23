"""What routes take from the request: the resources, a session and the person."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..resources import Resources
from ..schemas.common import ErrorBody
from ..services.context import Context, Paging
from ..services.people import Actor, actor_of

# "4XX" also keeps FastAPI from documenting its own 422, which these routes never send.
REFUSALS: dict[int | str, dict[str, Any]] = {"4XX": {"model": ErrorBody}, 503: {"model": ErrorBody}}


def get_resources(request: Request) -> Resources:
    """The process's clients."""
    resources: Resources = request.app.state.resources
    return resources


Store = Annotated[Resources, Depends(get_resources)]


async def get_db(resources: Store) -> AsyncIterator[AsyncSession]:
    """One database session per request; it takes a connection on its first query."""
    async with resources.sessions_db() as session:
        yield session


Db = Annotated[AsyncSession, Depends(get_db)]


def bearer(authorization: Annotated[str, Header()] = "") -> str | None:
    """The session token the web sends."""
    scheme, _, token = authorization.partition(" ")
    return token if scheme.lower() == "bearer" and token else None


Token = Annotated[str | None, Depends(bearer)]


async def current_actor(db: Db, resources: Store, token: Token) -> Actor:
    """The signed-in person, or 401."""
    return await actor_of(db, resources, token)


Me = Annotated[Actor, Depends(current_actor)]


def context(actor: Me, db: Db, resources: Store) -> Context:
    """The request of a signed-in person."""
    return Context(db, resources, actor)


Signed = Annotated[Context, Depends(context)]


def paging(
    cursor: Annotated[str | None, Query()] = None,
    limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> Paging:
    """``cursor`` and ``limit`` of a list."""
    return Paging(cursor, limit)


Paged = Annotated[Paging, Depends(paging)]


def client_address(
    request: Request, x_forwarded_for: Annotated[str | None, Header()] = None
) -> str:
    """Who to count attempts against. The web overwrites this header with the visitor's address;
    it is not appended to."""
    return (x_forwarded_for or "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown"
    )


Client = Annotated[str, Depends(client_address)]
