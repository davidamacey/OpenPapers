"""A scratch PostgreSQL database for the db tier.

``MIGRATION_TEST_URL`` is a ``postgresql+psycopg://`` URL of a server whose role may create
databases and extensions.

Provenance: the shape of OpenSuite's tests/db/test_migrations.py (commit b724b6f).
"""

from __future__ import annotations

import contextlib
import os
import uuid
from collections.abc import Iterator
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.pool import NullPool

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "backend" / "alembic.ini"


@contextlib.contextmanager
def scratch_database() -> Iterator[str]:
    """An empty database, dropped afterwards."""
    server = make_url(os.environ["MIGRATION_TEST_URL"])
    name = f"migration_{uuid.uuid4().hex}"
    admin = create_engine(server, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        yield server.set(database=name).render_as_string(hide_password=False)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def alembic_config(url: str) -> Config:
    """The repository's Alembic configuration pointed at ``url``."""
    made = Config(str(ALEMBIC_INI))
    made.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return made


@contextlib.contextmanager
def migrated_database() -> Iterator[str]:
    """A scratch database at head."""
    with scratch_database() as url:
        command.upgrade(alembic_config(url), "head")
        yield url
