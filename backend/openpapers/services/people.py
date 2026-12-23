"""The person behind a request, and the local sign-in."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..auth.local import check_password, hash_password, subject_of
from ..errors import PapersError, rate_limited, signin_required
from ..repos import people, shares
from ..resources import Resources
from ..schemas.session import Me, Role, SessionIn, SessionOut


@dataclass(frozen=True)
class Actor:
    """Who is asking."""

    id: int
    public_id: UUID
    name: str
    email: str | None
    role: Role
    ask_enabled: bool
    # The program that reads for this person; None for the person's own session.
    principal_id: int | None = None

    @property
    def delegated(self) -> bool:
        """Whether a program is reading: what may not leave the house is then left out."""
        return self.principal_id is not None

    @property
    def is_admin(self) -> bool:
        """Whether the person manages others' documents they can read."""
        return self.role == "admin"

    def me(self) -> Me:
        """The wire form."""
        return Me(
            id=self.public_id,
            name=self.name,
            email=self.email,
            role=self.role,
            ask_enabled=self.ask_enabled,
        )


@dataclass(frozen=True)
class NewAccount:
    """A local account an admin makes."""

    login: str
    name: str
    role: Role
    email: str | None = None


async def actor_of(db: AsyncSession, resources: Resources, token: str | None) -> Actor:
    """The person of a live session whose account is not disabled."""
    public_id = await resources.sessions.resolve(token) if token else None
    if public_id is None:
        raise signin_required()
    row = await people.by_public_id(db, public_id)
    # The connection goes back to the pool before any body is read or sent.
    await db.commit()
    if row is None or row.disabled_at is not None:
        raise signin_required()
    return Actor(row.id, row.public_id, row.display_name, row.email, row.role, row.ask_enabled)


async def sign_in(
    db: AsyncSession, resources: Resources, body: SessionIn, client: str
) -> SessionOut:
    """Exchange a name and password for a session token."""
    if resources.settings.auth != "local":
        raise PapersError(403, "forbidden", "Sign in through the gate.")
    wait = await resources.logins.hit(client)
    if wait is not None:
        raise rate_limited(wait)
    row = await people.by_subject(db, subject_of(body.login))
    await db.commit()
    stored = row.password_argon2 if row is not None and row.disabled_at is None else None
    if not await check_password(stored, body.password.get_secret_value()) or row is None:
        raise PapersError(401, "signin_failed", "That name or password is not right.")
    token, expires_at = await resources.sessions.create(row.public_id)
    return SessionOut(token=token, expires_at=expires_at)


async def create_account(db: AsyncSession, account: NewAccount, password: str) -> None:
    """A local account in its team: Kids for a child, else Family."""
    subject = subject_of(account.login)
    if await people.by_subject(db, subject) is not None:
        raise PapersError(409, "duplicate", "That sign-in name is taken.")
    person_id = await people.add(
        db,
        people.NewPerson(
            subject=subject,
            display_name=account.name,
            email=account.email,
            role=account.role,
            password_argon2=await asyncio.to_thread(hash_password, password),
        ),
    )
    await people.join_team(db, person_id, "kids" if account.role == "child" else "family")
    await shares.recompute_readers(db, shares.opened_by_visibility())
    await db.commit()
