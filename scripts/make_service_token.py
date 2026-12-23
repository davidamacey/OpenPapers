#!/usr/bin/env python3
"""Service tokens and grants: ``scripts/make_service_token.py create hearth --out FILE``.

Run it where the database answers, with the same settings as the API (in the ``api`` container,
with a folder mounted for ``--out``). A new token is written once into that file, readable by its
owner alone; it is never printed or logged, and the database keeps only its hash.

``create`` | ``rotate`` | ``revoke`` a principal's tokens; ``grant`` | ``ungrant`` a person a
principal may act for; ``list`` tokens; ``people`` with the ids ``grant`` takes.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

# Run from the repository: the package is not installed.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy.ext.asyncio import AsyncSession

from openpapers.auth import service_tokens
from openpapers.db.session import create_engine, session_factory
from openpapers.errors import PapersError, bad_request
from openpapers.repos import people, service
from openpapers.settings import Settings


def parse(argv: list[str]) -> argparse.Namespace:
    """The command line."""
    parser = argparse.ArgumentParser(description="OpenPapers service tokens and grants.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("create", "rotate"):
        command = commands.add_parser(name)
        command.add_argument("principal", help="the program, e.g. hearth or opensuite")
        command.add_argument("--out", type=Path, required=True, help="the file for the token")
        command.add_argument("--days", type=int, default=service_tokens.MAX_LIFETIME.days)
    commands.choices["create"].add_argument(
        "--scope", action="append", help="repeat for more; hearth and opensuite have their own"
    )
    commands.choices["rotate"].add_argument(
        "--grace-hours", type=int, default=24, help="how long the old token still works"
    )
    commands.add_parser("revoke").add_argument("principal")
    for name in ("grant", "ungrant"):
        command = commands.add_parser(name)
        command.add_argument("principal")
        command.add_argument("person", type=UUID, help="the id `people` shows")
    commands.add_parser("list")
    commands.add_parser("people")
    return parser.parse_args(argv)


def _say(line: str) -> None:
    sys.stdout.write(f"{line}\n")


def _check_out(out: Path, command: str) -> None:
    if out.is_symlink() or (out.exists() and not out.is_file()):
        raise bad_request("--out is not a plain file.")
    if command == "create" and out.exists():
        raise bad_request("--out is already there; rotate replaces a token file.")


def _write_aside(out: Path, token: str) -> Path:
    """The token in a new file beside ``out``, readable by its owner alone."""
    aside = out.with_name(f".{out.name}.new")
    handle = os.open(aside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        file.write(f"{token}\n")
    return aside


async def _issue(args: argparse.Namespace, db: AsyncSession) -> None:
    """Make a token and put it into ``--out``: written aside first, so that a failed commit
    leaves no file and a failed write leaves no token."""
    out: Path = args.out
    _check_out(out, args.command)
    lifetime = timedelta(days=args.days)
    if args.command == "create":
        scopes = args.scope or list(service_tokens.DEFAULT_SCOPES.get(args.principal, ()))
        token = await service_tokens.create(db, args.principal, scopes, lifetime)
    else:
        grace = timedelta(hours=args.grace_hours)
        token = await service_tokens.rotate(db, args.principal, lifetime, grace)
    aside = _write_aside(out, token)
    try:
        await db.commit()
    except BaseException:
        os.unlink(aside)
        raise
    os.replace(aside, out)
    _say(f"The token is in {out}; it is not shown again. It ends in {args.days} days.")


async def _list(db: AsyncSession) -> None:
    now = datetime.now(UTC)
    for row in await service.tokens(db):
        if row.revoked_at is not None:
            state = "revoked"
        else:
            state = "live" if service_tokens.aware(row.expires_at) > now else "expired"
        used = f"{row.last_used_at:%Y-%m-%d %H:%M}" if row.last_used_at else "never"
        _say(
            f"{row.name}  token {row.id}  {state}  {','.join(row.scopes)}  "
            f"made {row.created_at:%Y-%m-%d}  ends {row.expires_at:%Y-%m-%d}  used {used}"
        )


async def run(args: argparse.Namespace, db: AsyncSession) -> None:
    """One command on a session.

    Raises:
        PapersError: an unknown principal or person, or a token outside the rules.
    """
    if args.command in ("create", "rotate"):
        await _issue(args, db)
    elif args.command == "list":
        await _list(db)
    elif args.command == "people":
        for person in await people.active(db):
            _say(f"{person.public_id}  {person.subject}  {person.display_name}")
    elif args.command == "revoke":
        ended = await service_tokens.revoke(db, args.principal)
        await db.commit()
        _say(f"Revoked {ended} token(s) of {args.principal}.")
    else:
        granted = args.command == "grant"
        changed = await service_tokens.set_grant(db, args.principal, args.person, granted=granted)
        await db.commit()
        _say("Done." if changed else "Nothing to change.")


async def _main(args: argparse.Namespace) -> None:
    engine = create_engine(Settings())
    try:
        async with session_factory(engine)() as db:
            await run(args, db)
    finally:
        await engine.dispose()


def main() -> int:
    """Run the command of the command line."""
    args = parse(sys.argv[1:])
    try:
        asyncio.run(_main(args))
    except PapersError as error:
        sys.stderr.write(f"{error.message}\n")
        return 1
    except OSError as error:
        sys.stderr.write(f"Could not write the token file: {error.strerror}.\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
