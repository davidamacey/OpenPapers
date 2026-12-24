"""What routes take from the request: the resources, a session and the person."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Header, Query, Request, Security
from fastapi.security import SecurityScopes
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.on_behalf_of import HEADER, acting_for, as_itself, invalid
from ..auth.service_tokens import Caller, is_service_token
from ..errors import signin_required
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


def named_people(request: Request) -> list[str]:
    """The values of ``X-Suite-On-Behalf-Of``, as many as were sent."""
    return request.headers.getlist(HEADER)


Named = Annotated[list[str], Depends(named_people)]


async def current_actor(
    scopes: SecurityScopes, db: Db, resources: Store, token: Token, named: Named
) -> Actor:
    """The signed-in person, or the person a service token reads for.

    A route that declares no scope is closed to service tokens.
    """
    if token is not None and is_service_token(token):
        return await acting_for(db, resources, token, scopes.scopes, named)
    actor = await actor_of(db, resources, token)
    if named:
        # A person cannot switch person: refused, not ignored.
        raise invalid()
    return actor


Me = Annotated[Actor, Depends(current_actor)]
# Also open to a program with the scope. One tuple of scopes per route: the dependency is then
# resolved, and the request counted, once.
Reader = Annotated[Actor, Security(current_actor, scopes=["docs:read"])]
Searcher = Annotated[Actor, Security(current_actor, scopes=["search:read"])]


def program(scope: str | None) -> Callable[..., Coroutine[Any, Any, Caller]]:
    """A dependency for routes only programs call: a service token with ``scope``, acting for
    nobody."""

    async def caller(db: Db, resources: Store, token: Token, named: Named) -> Caller:
        if token is None or not is_service_token(token):
            raise signin_required()
        return await as_itself(db, resources, token, scope, named)

    return caller


def context(actor: Me, db: Db, resources: Store) -> Context:
    """The request of a signed-in person."""
    return Context(db, resources, actor)


Signed = Annotated[Context, Depends(context)]


def reading_context(actor: Reader, db: Db, resources: Store) -> Context:
    """The request of somebody who reads a document: a person, or a program for one."""
    return Context(db, resources, actor)


ReaderContext = Annotated[Context, Depends(reading_context)]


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
