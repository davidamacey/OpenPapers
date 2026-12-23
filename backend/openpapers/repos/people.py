"""People and their teams."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import Row, insert, select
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
)


@dataclass(frozen=True)
class NewPerson:
    """The columns of a new account."""

    subject: str
    display_name: str
    email: str | None
    role: str
    password_argon2: str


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
