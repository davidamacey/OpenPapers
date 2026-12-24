"""The nightly ``pg_dump`` into ``backups/`` beside the store (plan section 8).

Custom format, restored with ``pg_restore``
(https://www.postgresql.org/docs/18/app-pgdump.html). The password goes in the environment of the
one program that needs it, never on its command line. Nothing it prints is kept or logged.
"""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from ..clients.process import run_bounded
from ..settings import Settings

KEEP = 14
TIME_LIMIT_S = 3300
_PREFIX = "openpapers-"
_SUFFIX = ".dump"

log = logging.getLogger(__name__)


class BackupError(Exception):
    """No dump was made; the older ones are as they were."""


def _fail(reason: str) -> BackupError:
    log.error("database backup failed: %s", reason)
    return BackupError(reason)


def _argv(settings: Settings, target: Path) -> list[str]:
    return [
        "pg_dump",
        "--format=custom",
        "--no-password",
        f"--host={settings.db_host}",
        f"--port={settings.db_port}",
        f"--username={settings.db_user}",
        f"--dbname={settings.db_name}",
        f"--file={target}",
    ]


def backup_database(settings: Settings) -> None:
    """Dump the database, then delete all but the newest ``KEEP`` dumps."""
    folder = settings.store_dir.parent / "backups"
    # Not made here: a missing mount would fill the container's own disk.
    if not folder.is_dir():
        raise _fail("no_folder")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = folder / f"{_PREFIX}{stamp}{_SUFFIX}"
    part = target.with_name(f"{target.name}.part")
    password = settings.db_password
    env = {"PGPASSWORD": password.get_secret_value()} if password else {}
    try:
        # Made first, so that pg_dump writes into a file nobody else can read.
        os.close(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        finished = run_bounded(_argv(settings, part), timeout_s=TIME_LIMIT_S, env=env)
        if finished.timed_out:
            raise _fail("timeout")
        if finished.returncode != 0:
            raise _fail(f"pg_dump exit {finished.returncode}")
        os.replace(part, target)
    except OSError as error:
        raise _fail(type(error).__name__) from None
    finally:
        part.unlink(missing_ok=True)
    dumps = sorted(folder.glob(f"{_PREFIX}*{_SUFFIX}"), reverse=True)
    for old in dumps[KEEP:]:
        old.unlink(missing_ok=True)
    log.info("database backup written, %d kept", min(len(dumps), KEEP))
