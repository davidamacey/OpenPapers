"""The database address.

Provenance: ``database_url`` copied from OpenSuite's portal/db/session.py (commit b724b6f).
"""

from __future__ import annotations

from sqlalchemy import URL

from ..settings import Settings


def database_url(settings: Settings) -> URL:
    """The psycopg 3 URL of the database; printing it hides the password."""
    password = settings.db_password
    return URL.create(
        "postgresql+psycopg",
        username=settings.db_user,
        password=password.get_secret_value() if password else None,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )
