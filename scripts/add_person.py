#!/usr/bin/env python3
"""Make a local account: ``scripts/add_person.py LOGIN --name NAME --role member``.

Run it where the database answers, with the same settings as the API (in the ``api`` container).
The password is asked for and never taken from the command line.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from pathlib import Path
from typing import get_args

# Run from the repository: the package is not installed.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from openpapers.db.session import create_engine, session_factory
from openpapers.errors import PapersError
from openpapers.schemas.session import Role
from openpapers.services.people import NewAccount, create_account
from openpapers.settings import Settings

MIN_PASSWORD_CHARS = 10
# A new family member recomputes the readers of every shared document.
STATEMENT_TIMEOUT_MS = 120_000


async def _create(account: NewAccount, password: str) -> None:
    engine = create_engine(Settings(), statement_timeout_ms=STATEMENT_TIMEOUT_MS)
    try:
        async with session_factory(engine)() as db:
            await create_account(db, account, password)
    finally:
        await engine.dispose()


def main() -> int:
    """Ask for the password and make the account."""
    parser = argparse.ArgumentParser(description="Make a local OpenPapers account.")
    parser.add_argument("login", help="the sign-in name")
    parser.add_argument("--name", required=True, help="the name others see")
    parser.add_argument("--role", choices=get_args(Role), default="member")
    parser.add_argument("--email", help="adopted by the gate's sign-in later")
    args = parser.parse_args()
    password = getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD_CHARS:
        sys.stderr.write(f"The password needs at least {MIN_PASSWORD_CHARS} characters.\n")
        return 1
    if getpass.getpass("Again: ") != password:
        sys.stderr.write("The passwords differ.\n")
        return 1
    try:
        asyncio.run(_create(NewAccount(args.login, args.name, args.role, args.email), password))
    except PapersError as error:
        sys.stderr.write(f"{error.message}\n")
        return 1
    sys.stdout.write("Account made.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
