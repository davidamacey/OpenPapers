"""Sign-in through the household's gate (plan section 15.2; OpenSuite's
``home-network-sign-in.md`` section 2.3).

The gate says who somebody is in ``Remote-*`` headers. They count only beside the gate's secret
(``X-Gate-Secret``), and the app's port is on loopback: the API refuses to start otherwise. Roles
come from the group names alone.
"""

from __future__ import annotations

import hmac
import ipaddress
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import bad_request, forbidden, signin_required
from ..repos import people, shares
from ..resources import Resources
from ..schemas.session import Role, SessionOut
from ..settings import Settings

MIN_SECRET_CHARS = 32
# The gate's group names, and the teams they are.
ADMINS = "Admins"
FAMILY = "Family"
KIDS = "Kids"
_TEAMS = ((FAMILY, "family"), (KIDS, "kids"))
# user, e-mail, name, groups: the longest of each that is read.
_BOUNDS = (150, 254, 200, 2000)
# A change of groups recomputes who reads every document that teams open: longer than a request's
# statement may normally take.
RECOMPUTE_TIMEOUT_MS = 60_000


@dataclass(frozen=True)
class Identity:
    """What the gate says about a visitor."""

    user: str
    email: str
    name: str
    groups: frozenset[str]

    @property
    def subject(self) -> str:
        """The ``person.subject`` of a gate sign-in."""
        return f"gate:{self.user}"

    @property
    def role(self) -> Role:
        """A child is in ``Kids`` and not in ``Family``, whatever else they are in."""
        if KIDS in self.groups and FAMILY not in self.groups:
            return "child"
        return "admin" if ADMINS in self.groups else "member"

    @property
    def teams(self) -> set[str]:
        """The team keys of the groups."""
        return {key for group, key in _TEAMS if group in self.groups}


def _loopback(bind: str) -> bool:
    host = bind.strip().removeprefix("[").removesuffix("]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def load_secret(settings: Settings) -> str:
    """The gate's secret, read once at start.

    Raises:
        RuntimeError: the port is not on loopback, or the file cannot be read or is too short.
    """
    if not _loopback(settings.bind):
        raise RuntimeError("OPENPAPERS_AUTH=gate needs OPENPAPERS_BIND on a loopback address.")
    try:
        value = settings.gate_secret_file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        raise RuntimeError("OPENPAPERS_GATE_SECRET_FILE cannot be read.") from None
    if len(value) < MIN_SECRET_CHARS:
        raise RuntimeError(f"The gate secret needs at least {MIN_SECRET_CHARS} characters.")
    return value


def check(expected: str | None, given: str) -> None:
    """403 unless the request carries the gate's secret; ``expected`` is None without a gate."""
    if expected is None or not hmac.compare_digest(given.encode(), expected.encode()):
        raise forbidden()


def _text(header: str) -> str:
    """A header's words: the server reads bytes as latin-1, the gate sends UTF-8."""
    try:
        return header.encode("latin-1").decode("utf-8").strip()
    except (UnicodeEncodeError, UnicodeDecodeError):
        return header.strip()


def identity(user: str, email: str, name: str, groups: str) -> Identity:
    """The visitor of the ``Remote-*`` headers.

    Raises:
        PapersError: 401 without a user; 400 for a header longer than is read.
    """
    values = [_text(value) for value in (user, email, name, groups)]
    if any(len(value) > bound for value, bound in zip(values, _BOUNDS, strict=True)):
        raise bad_request()
    user, email, name, groups = values
    if not user:
        raise signin_required()
    named = frozenset(part.strip() for part in groups.split(",") if part.strip())
    return Identity(user, email, name or user, named)


async def _known(db: AsyncSession, who: Identity) -> Row[Any] | None:
    """Their account: the gate's own, else a local one with the same e-mail, which keeps its
    sign-in name and password as the way back in when the gate is down."""
    row = await people.by_subject(db, who.subject)
    if row is None and who.email:
        found = await people.by_email(db, who.email)
        if found is not None and found.subject.startswith("local:"):
            return found
    return row


async def _free_email(db: AsyncSession, email: str, person_id: int | None) -> bool:
    holder = await people.by_email(db, email)
    return holder is None or holder.id == person_id


async def _add(db: AsyncSession, who: Identity) -> int:
    new = people.NewPerson(
        subject=who.subject,
        display_name=who.name,
        email=who.email if who.email and await _free_email(db, who.email, None) else None,
        role=who.role,
        password_argon2=None,
    )
    try:
        async with db.begin_nested():
            return await people.add(db, new)
    except IntegrityError:
        # Two first visits at once: the other one made the account.
        row = await people.by_subject(db, who.subject)
        if row is None:
            raise
        return int(row.id)


async def _sync(db: AsyncSession, row: Row[Any], who: Identity) -> None:
    wanted: dict[str, str] = {"display_name": who.name, "role": who.role}
    if who.email and await _free_email(db, who.email, row.id):
        wanted["email"] = who.email
    changed = {name: value for name, value in wanted.items() if getattr(row, name) != value}
    if changed:
        await people.change(db, row.id, **changed)


async def _join(db: AsyncSession, person_id: int, wanted: set[str]) -> None:
    held = await people.teams_of(db, person_id)
    if held == wanted:
        return
    for key in wanted - held:
        await people.join_team(db, person_id, key)
    for key in held - wanted:
        await people.leave_team(db, person_id, key)
    await shares.allow_long(db, RECOMPUTE_TIMEOUT_MS)
    await shares.recompute_readers(db, shares.opened_by_teams())


async def sign_in(db: AsyncSession, resources: Resources, who: Identity) -> SessionOut:
    """The person the gate vouches for, made at their first visit, with a new session.

    Raises:
        PapersError: 403 for a disabled account.
    """
    row = await _known(db, who)
    if row is None:
        person_id = await _add(db, who)
    elif row.disabled_at is not None:
        raise forbidden()
    else:
        person_id = row.id
        await _sync(db, row, who)
    await _join(db, person_id, who.teams)
    public_id = await people.public_id(db, person_id)
    await db.commit()
    token, expires_at = await resources.sessions.create(public_id)
    return SessionOut(token=token, expires_at=expires_at)
