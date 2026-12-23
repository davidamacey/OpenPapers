"""Service principals, their tokens and grants. A token is only ever looked up by its digest."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Row, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Person, ServiceGrant, ServicePrincipal, ServiceToken
from . import Query


def token_statement(digest: bytes) -> Query:
    """Q-token (``uq_service_token_token_sha256``), live or not: a refusal names its token."""
    return (
        select(
            ServiceToken.id,
            ServiceToken.principal_id,
            ServiceToken.scopes,
            ServiceToken.expires_at,
            ServiceToken.revoked_at,
            ServicePrincipal.name,
            ServicePrincipal.public_id.label("principal_public_id"),
        )
        .join(ServicePrincipal, ServicePrincipal.id == ServiceToken.principal_id)
        .where(ServiceToken.token_sha256 == digest)
    )


def granted_statement(principal_id: int, person: UUID) -> Query:
    """Q-granted: a person the principal may act for, who may sign in (``uq_person_public_id``,
    ``pk_service_grant``)."""
    return (
        select(
            Person.id,
            Person.public_id,
            Person.display_name,
            Person.email,
            Person.role,
            Person.ask_enabled,
        )
        .join(ServiceGrant, ServiceGrant.person_id == Person.id)
        .where(
            ServiceGrant.principal_id == principal_id,
            Person.public_id == person,
            Person.disabled_at.is_(None),
        )
    )


def people_statement(principal_id: int, limit: int) -> Query:
    """Q-grants: whom the principal may act for (``pk_service_grant``)."""
    return (
        select(Person.public_id, Person.display_name)
        .join(ServiceGrant, ServiceGrant.person_id == Person.id)
        .where(ServiceGrant.principal_id == principal_id, Person.disabled_at.is_(None))
        .order_by(Person.id)
        .limit(limit)
    )


async def find_token(session: AsyncSession, digest: bytes) -> Row[Any] | None:
    """The token with this digest."""
    return (await session.execute(token_statement(digest))).first()


async def touch(session: AsyncSession, token_id: int, now: datetime, stale: datetime) -> None:
    """Note the use, at most once per ``now - stale`` (``pk_service_token``)."""
    await session.execute(
        update(ServiceToken)
        .where(
            ServiceToken.id == token_id,
            or_(ServiceToken.last_used_at.is_(None), ServiceToken.last_used_at < stale),
        )
        .values(last_used_at=now)
    )


async def granted(session: AsyncSession, principal_id: int, person: UUID) -> Row[Any] | None:
    """The person, when the principal may act for them now."""
    return (await session.execute(granted_statement(principal_id, person))).first()


async def people(session: AsyncSession, principal_id: int, limit: int) -> list[Row[Any]]:
    """At most ``limit`` granted people who may sign in."""
    return list((await session.execute(people_statement(principal_id, limit))).all())


# The administration's statements (scripts/make_service_token.py). The tables they read hold one
# household's principals and tokens: a handful of rows each.


async def principal_id(session: AsyncSession, name: str) -> int | None:
    """The principal of this name (``uq_service_principal_name``)."""
    statement = select(ServicePrincipal.id).where(ServicePrincipal.name == name)
    found: int | None = (await session.execute(statement)).scalar()
    return found


async def add_principal(session: AsyncSession, name: str) -> int:
    """A new principal; its id."""
    statement = insert(ServicePrincipal).values(name=name).returning(ServicePrincipal.id)
    return int((await session.execute(statement)).scalar_one())


async def add_token(
    session: AsyncSession,
    principal: int,
    digest: bytes,
    scopes: list[str],
    expires_at: datetime,
) -> int:
    """A new token's row; its id."""
    statement = (
        insert(ServiceToken)
        .values(principal_id=principal, token_sha256=digest, scopes=scopes, expires_at=expires_at)
        .returning(ServiceToken.id)
    )
    return int((await session.execute(statement)).scalar_one())


async def end_tokens(
    session: AsyncSession,
    principal: int,
    now: datetime,
    *,
    until: datetime | None = None,
    keep: int | None = None,
) -> int:
    """Revoke the principal's live tokens now, or let them expire at ``until``; how many.

    ``keep`` is a token left alone (the one a rotation just made).
    """
    statement = update(ServiceToken).where(
        ServiceToken.principal_id == principal,
        ServiceToken.revoked_at.is_(None),
        ServiceToken.expires_at > now,
    )
    if keep is not None:
        statement = statement.where(ServiceToken.id != keep)
    if until is None:
        statement = statement.values(revoked_at=now)
    else:
        # Never longer than it already had.
        statement = statement.where(ServiceToken.expires_at > until).values(expires_at=until)
    changed = await session.execute(statement.returning(ServiceToken.id))
    return len(changed.all())


async def tokens(session: AsyncSession) -> list[Row[Any]]:
    """Every principal with every token of it, newest token last."""
    statement = (
        select(
            ServicePrincipal.name,
            ServiceToken.id,
            ServiceToken.scopes,
            ServiceToken.created_at,
            ServiceToken.expires_at,
            ServiceToken.revoked_at,
            ServiceToken.last_used_at,
        )
        .join(ServiceToken, ServiceToken.principal_id == ServicePrincipal.id)
        .order_by(ServicePrincipal.name, ServiceToken.id)
    )
    found = await session.execute(statement)
    return [*found.all()]


async def add_grant(session: AsyncSession, principal: int, person: int) -> bool:
    """Let the principal act for the person; False when it already may."""
    there = select(func.count()).where(
        ServiceGrant.principal_id == principal, ServiceGrant.person_id == person
    )
    if (await session.execute(there)).scalar_one():
        return False
    await session.execute(insert(ServiceGrant).values(principal_id=principal, person_id=person))
    return True


async def remove_grant(session: AsyncSession, principal: int, person: int) -> bool:
    """Take the grant back; False when there was none."""
    statement = (
        delete(ServiceGrant)
        .where(ServiceGrant.principal_id == principal, ServiceGrant.person_id == person)
        .returning(ServiceGrant.person_id)
    )
    return (await session.execute(statement)).first() is not None
