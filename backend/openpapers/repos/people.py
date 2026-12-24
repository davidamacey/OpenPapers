"""People and their teams."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Row, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import Person, Team, TeamMember
from . import Query

# A household: the share picker never lists more.
MAX_PEOPLE = 100

_COLUMNS = (
    Person.id,
    Person.public_id,
    Person.display_name,
    Person.email,
    Person.role,
    Person.ask_enabled,
    Person.disabled_at,
    Person.password_argon2,
    Person.subject,
)


@dataclass(frozen=True)
class NewPerson:
    """The columns of a new account."""

    subject: str
    display_name: str
    email: str | None
    role: str
    password_argon2: str | None


def by_email_statement(email: str) -> Query:
    """Q-adopt (``ix_person_email_lower``)."""
    return (
        select(*_COLUMNS)
        .where(func.lower(Person.email) == email.lower())
        .order_by(Person.id)
        .limit(1)
    )


def teams_statement(person_id: int) -> Query:
    """The keys of a person's teams (``pk_team_member``; two teams)."""
    return (
        select(Team.key)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .where(TeamMember.person_id == person_id)
    )


def by_subject_statement(subject: str) -> Query:
    """Q-signin (``uq_person_subject``)."""
    return select(*_COLUMNS).where(Person.subject == subject)


def by_public_id_statement(public_id: UUID) -> Query:
    """The person behind a session (``uq_person_public_id``)."""
    return select(*_COLUMNS).where(Person.public_id == public_id)


def active_statement() -> Query:
    """The household, for the share picker; a table of a few rows."""
    return (
        select(*_COLUMNS)
        .where(Person.disabled_at.is_(None))
        .order_by(Person.display_name, Person.id)
        .limit(MAX_PEOPLE)
    )


async def by_subject(session: AsyncSession, subject: str) -> Row[Any] | None:
    """The account of a sign-in name."""
    return (await session.execute(by_subject_statement(subject))).first()


async def by_email(session: AsyncSession, email: str) -> Row[Any] | None:
    """The oldest account with this e-mail, whatever the case."""
    return (await session.execute(by_email_statement(email))).first()


async def by_public_id(session: AsyncSession, public_id: UUID) -> Row[Any] | None:
    """A person by the id the wire knows."""
    return (await session.execute(by_public_id_statement(public_id))).first()


async def active(session: AsyncSession) -> list[Row[Any]]:
    """Everybody who can be shared with."""
    return list((await session.execute(active_statement())).all())


async def add(session: AsyncSession, new: NewPerson) -> int:
    """A new account; its key."""
    statement = insert(Person).values(**asdict(new)).returning(Person.id)
    return int((await session.execute(statement)).scalar_one())


async def team_id(session: AsyncSession, key: str) -> int:
    """The key of a seeded team (``uq_team_key``)."""
    return int((await session.execute(select(Team.id).where(Team.key == key))).scalar_one())


async def join_team(session: AsyncSession, person_id: int, key: str) -> None:
    """Put a person into a team."""
    await session.execute(
        insert(TeamMember).values(team_id=await team_id(session, key), person_id=person_id)
    )


async def public_id(session: AsyncSession, person_id: int) -> UUID:
    """The id the wire knows (``pk_person``)."""
    statement = select(Person.public_id).where(Person.id == person_id)
    found: UUID = (await session.execute(statement)).scalar_one()
    return found


async def change(session: AsyncSession, person_id: int, **values: str) -> None:
    """Set columns of an account (``pk_person``)."""
    await session.execute(update(Person).where(Person.id == person_id).values(**values))


async def teams_of(session: AsyncSession, person_id: int) -> set[str]:
    """The keys of the person's teams."""
    return set((await session.execute(teams_statement(person_id))).scalars())


async def leave_team(session: AsyncSession, person_id: int, key: str) -> None:
    """Take a person out of a team (``pk_team_member``)."""
    await session.execute(
        delete(TeamMember).where(
            TeamMember.team_id == await team_id(session, key), TeamMember.person_id == person_id
        )
    )
