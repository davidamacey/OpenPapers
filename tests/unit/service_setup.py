"""Service principals, tokens, grants and chunks as the tests of service access seed them.

Rows are written directly, so that what a test asserts does not depend on the code it tests.
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from api_harness import Harness
from sqlalchemy import insert, update

from openpapers.db.models import Chunk, Person, ServiceGrant, ServicePrincipal, ServiceToken

HEARTH = ("search:read", "docs:read")
FEED = ("suite:feed",)
ON_BEHALF = "x-suite-on-behalf-of"


def token_text(seed: str) -> str:
    """A token of the right shape that differs by ``seed``."""
    return "opst_" + (seed + "x" * 43)[:43]


def principal(harness: Harness, name: str, people: Sequence[int] = ()) -> int:
    """A principal and its grants."""
    with harness.engine.begin() as connection:
        key = connection.execute(
            insert(ServicePrincipal).values(name=name).returning(ServicePrincipal.id)
        ).scalar_one()
        for person in people:
            connection.execute(insert(ServiceGrant).values(principal_id=key, person_id=person))
    return int(key)


def token(
    harness: Harness,
    principal_id: int,
    seed: str,
    scopes: Sequence[str] = HEARTH,
    **columns: Any,
) -> str:
    """A live token of the principal; ``columns`` make it an expired or revoked one. Its text."""
    made = token_text(seed)
    with harness.engine.begin() as connection:
        connection.execute(
            insert(ServiceToken).values(
                principal_id=principal_id,
                token_sha256=hashlib.sha256(made.encode()).digest(),
                scopes=list(scopes),
                **{"expires_at": datetime.now(UTC) + timedelta(days=30), **columns},
            )
        )
    return made


def bearer(value: str, person: uuid.UUID | None = None) -> dict[str, str]:
    """The headers of a program, acting for ``person``."""
    headers = {"authorization": f"Bearer {value}"}
    if person is not None:
        headers[ON_BEHALF] = str(person)
    return headers


def disable(harness: Harness, person_id: int) -> None:
    with harness.engine.begin() as connection:
        connection.execute(
            update(Person).where(Person.id == person_id).values(disabled_at=datetime.now(UTC))
        )


def chunk(
    harness: Harness,
    document_id: int,
    ordinal: int,
    elements: Sequence[tuple[int, str]],
    **columns: Any,
) -> None:
    """A chunk of the document's content; ``elements`` are (page, words)."""
    made = [{"page": page, "text": words, "box": [0.1, 0.2, 0.9, 0.25]} for page, words in elements]
    # Read first: the harness has one connection, and a second user would end this transaction.
    blob = harness_blob(harness, document_id)
    with harness.engine.begin() as connection:
        connection.execute(
            insert(Chunk).values(
                blob_id=blob,
                recipe=1,
                ordinal=ordinal,
                **{"kind": "text", "heading": "", **columns},
                page_from=min(page for page, _ in elements),
                page_to=max(page for page, _ in elements),
                elements=made,
                text=" ".join(words for _, words in elements),
                token_count=1,
            )
        )


def harness_blob(harness: Harness, document_id: int) -> int:
    return int(
        harness.rows("SELECT current_blob_id FROM document WHERE id = :d", d=document_id)[0][0]
    )
