"""Service tokens (OpenSuite's ``service-access.md``): making them, and knowing one again.

A token is 256 random bits behind a prefix; only its SHA-256 digest is stored, so it is shown
once. Nothing here logs a token, and no refusal says which of its checks failed.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import NoReturn
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import PapersError, bad_request, not_found, rate_limited, signin_required
from ..repos import audit, people, service
from ..resources import Resources

PREFIX = "opst_"
_SHAPE = re.compile(r"opst_[A-Za-z0-9_-]{43}")
FEED_SCOPE = "suite:feed"
# What a program may do, and which of it may be done for a person (reading only).
DELEGATED = ("search:read", "docs:read")
SCOPES = (FEED_SCOPE, *DELEGATED)
# The principals of plan section 15.3 and what each gets.
DEFAULT_SCOPES = {"opensuite": (FEED_SCOPE,), "hearth": DELEGATED}
MAX_LIFETIME = timedelta(days=365)
# "Last used" is written at most this often.
USED_EVERY = timedelta(hours=1)


@dataclass(frozen=True)
class Caller:
    """The program behind a live token."""

    token_id: int
    principal_id: int
    principal_public_id: UUID
    name: str
    scopes: tuple[str, ...]
    expires_at: datetime


def is_service_token(value: str | None) -> bool:
    """Whether a bearer value is meant as a service token rather than a session."""
    return value is not None and value.startswith(PREFIX)


def digest(token: str) -> bytes:
    """What the database keeps of a token."""
    return hashlib.sha256(token.encode()).digest()


def aware(moment: datetime) -> datetime:
    """A time of the database, which holds UTC, with its zone."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


async def refuse(
    db: AsyncSession, resources: Resources, caller: Caller, error: PapersError
) -> NoReturn:
    """Record a known token's refusal (capped) and raise it."""
    if await resources.services.may_record(caller.token_id):
        detail = {"code": error.code, "token": str(caller.token_id)}
        await audit.record_program(db, "service_refused", caller.principal_id, detail)
    await db.commit()
    raise error


async def authenticate(db: AsyncSession, resources: Resources, token: str) -> Caller:
    """The program of a live token, counted against the token's limit.

    Raises:
        PapersError: 401 for a token that is malformed, unknown, expired or revoked (one answer
            for all); 429 over the limit.
    """
    if not _SHAPE.fullmatch(token):
        raise signin_required()
    row = await service.find_token(db, digest(token))
    if row is None:
        await db.commit()
        raise signin_required()
    caller = Caller(
        row.id,
        row.principal_id,
        row.principal_public_id,
        row.name,
        tuple(row.scopes),
        aware(row.expires_at),
    )
    if row.revoked_at is not None or caller.expires_at <= datetime.now(UTC):
        await refuse(db, resources, caller, signin_required())
    wait = await resources.services.token(caller.token_id)
    if wait is not None:
        await refuse(db, resources, caller, rate_limited(wait))
    return caller


async def used(db: AsyncSession, caller: Caller) -> None:
    """Note a served request and give the connection back to the pool."""
    now = datetime.now(UTC)
    await service.touch(db, caller.token_id, now, now - USED_EVERY)
    await db.commit()


# The administration (scripts/make_service_token.py). Nothing here commits: the script commits
# once the token is safe in its file.


async def _principal(db: AsyncSession, name: str) -> int:
    found = await service.principal_id(db, name)
    if found is None:
        raise not_found()
    return found


async def _new_token(
    db: AsyncSession, principal: int, scopes: list[str], lifetime: timedelta, action: str
) -> tuple[str, int]:
    if not scopes or not set(scopes) <= set(SCOPES):
        raise bad_request(f"The scopes are: {', '.join(SCOPES)}.")
    if not timedelta(0) < lifetime <= MAX_LIFETIME:
        raise bad_request(f"A token lives at most {MAX_LIFETIME.days} days.")
    token = PREFIX + secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + lifetime
    token_id = await service.add_token(db, principal, digest(token), scopes, expires_at)
    await audit.record_program(db, action, principal, {"token": str(token_id)})
    return token, token_id


async def create(db: AsyncSession, name: str, scopes: list[str], lifetime: timedelta) -> str:
    """A token for the principal of this name, made if it is not there yet."""
    principal = await service.principal_id(db, name)
    if principal is None:
        principal = await service.add_principal(db, name)
        await audit.record_program(db, "principal_create", principal)
    token, _ = await _new_token(db, principal, scopes, lifetime, "token_create")
    return token


async def rotate(db: AsyncSession, name: str, lifetime: timedelta, grace: timedelta) -> str:
    """A new token with the newest token's scopes; the old ones end after ``grace``."""
    principal = await _principal(db, name)
    held = [row for row in await service.tokens(db) if row.name == name]
    if not held:
        raise not_found()
    token, token_id = await _new_token(db, principal, held[-1].scopes, lifetime, "token_rotate")
    now = datetime.now(UTC)
    until = now + grace if grace > timedelta(0) else None
    await service.end_tokens(db, principal, now, until=until, keep=token_id)
    return token


async def revoke(db: AsyncSession, name: str) -> int:
    """End every live token of the principal at once; how many."""
    principal = await _principal(db, name)
    ended = await service.end_tokens(db, principal, datetime.now(UTC))
    await audit.record_program(db, "token_revoke", principal)
    return ended


async def set_grant(db: AsyncSession, name: str, person: UUID, *, granted: bool) -> bool:
    """Let the principal act for a person, or take that back; False when nothing changed."""
    principal = await _principal(db, name)
    row = await people.by_public_id(db, person)
    if row is None:
        raise not_found()
    change = service.add_grant if granted else service.remove_grant
    if not await change(db, principal, row.id):
        return False
    action = "grant_add" if granted else "grant_remove"
    await audit.record_program(db, action, principal, {"person": str(person)})
    return True
