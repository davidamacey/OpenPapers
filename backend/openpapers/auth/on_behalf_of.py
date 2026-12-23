"""``X-Suite-On-Behalf-Of``: the one place that says whom a program reads for.

The answers are those of the table in ``service-access.md`` section 4.3. A request made for a
person runs as that person with less: reading only, and never an admin's reach.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import PapersError, forbidden, rate_limited
from ..repos import service
from ..resources import Resources
from ..schemas.session import Role
from ..services.people import Actor
from .service_tokens import DELEGATED, Caller, authenticate, refuse, used

HEADER = "x-suite-on-behalf-of"


def _required() -> PapersError:
    return PapersError(400, "on_behalf_of_required", "Say who this is for.")


def invalid() -> PapersError:
    """A header that names nobody, two people, or comes with a person's own sign-in."""
    return PapersError(400, "on_behalf_of_invalid", "The person this is for is not valid.")


def _not_allowed() -> PapersError:
    # One answer for no grant, an unknown person and a disabled one: none of them is told apart.
    return PapersError(403, "on_behalf_of_not_allowed", "You may not act for that person.")


def _read_only() -> PapersError:
    return PapersError(403, "on_behalf_of_read_only", "This cannot be done for a person.")


def _person_of(named: Sequence[str]) -> UUID | None:
    """The one canonical UUID the header holds, or nothing."""
    if len(named) != 1:
        return None
    try:
        person = UUID(named[0])
    except ValueError:
        return None
    return person if str(person) == named[0].lower() else None


async def acting_for(
    db: AsyncSession,
    resources: Resources,
    token: str,
    scopes: Sequence[str],
    named: Sequence[str],
) -> Actor:
    """The person a program reads for, on a route that needs ``scopes``.

    A route that declares no scope refuses every service token. ``named`` holds the values of the
    header, as many as were sent.

    Raises:
        PapersError: as the table says.
    """
    caller = await authenticate(db, resources, token)
    if not scopes or not set(scopes) <= set(caller.scopes) & set(DELEGATED):
        await refuse(db, resources, caller, forbidden())
    if not named:
        await refuse(db, resources, caller, _required())
    wanted = _person_of(named)
    if wanted is None:
        await refuse(db, resources, caller, invalid())
    row = await service.granted(db, caller.principal_id, wanted)
    if row is None:
        await refuse(db, resources, caller, _not_allowed())
    wait = await resources.services.person(caller.token_id, row.id)
    if wait is not None:
        await refuse(db, resources, caller, rate_limited(wait))
    await used(db, caller)
    role: Role = "member" if row.role == "admin" else row.role
    return Actor(
        row.id,
        row.public_id,
        row.display_name,
        row.email,
        role,
        row.ask_enabled,
        principal_id=caller.principal_id,
    )


async def as_itself(
    db: AsyncSession,
    resources: Resources,
    token: str,
    scope: str | None,
    named: Sequence[str],
) -> Caller:
    """The program itself, on a route nobody is acted for (the suite feed, who-am-I)."""
    caller = await authenticate(db, resources, token)
    if scope is not None and scope not in caller.scopes:
        await refuse(db, resources, caller, forbidden())
    if named:
        await refuse(db, resources, caller, _read_only())
    await used(db, caller)
    return caller
