"""The scheduled upkeep (plan 10.4): old links, old audit events, the trash, set-aside uploads
and the vector index."""

from __future__ import annotations

import asyncio
import logging
from contextlib import suppress
from datetime import UTC, datetime, timedelta

from ..db.session import create_engine
from ..repos import vector_index
from ..settings import Settings
from .context import Context

AUDIT_DAYS = 400
TRASH_DAYS = 30
PURGE_BATCH = 200
# One transaction deletes at most this many; a run stops after MAX_BATCHES and the next goes on.
AUDIT_BATCH = 5000
MAX_BATCHES = 200
FAILED_UPLOAD_AGE = timedelta(days=1)
FAILED_UPLOAD_LIMIT = 500
# The build outlasts the request path's statement limit; the task's time limit bounds it.
INDEX_TIME_LIMIT_S = 3300
# VectorChord's sizing (repos/vector_index.py), with OpenSuite's values.
INDEX_SIZING = vector_index.Sizing(min_rows=100_000, rows_per_list=500, build_threads=2)

log = logging.getLogger(__name__)


def expire_links(context: Context) -> None:
    """End the share links whose time is up."""
    ended = context.records.expire_links()
    if ended:
        log.info("%d share links expired", ended)


def prune_audit(context: Context) -> None:
    """Delete audit events older than ``AUDIT_DAYS``."""
    before = datetime.now(UTC) - timedelta(days=AUDIT_DAYS)
    for _ in range(MAX_BATCHES):
        if context.records.prune_audit(before, AUDIT_BATCH) < AUDIT_BATCH:
            return


def purge_trash(context: Context) -> None:
    """Delete what has been in the trash for ``TRASH_DAYS``, a batch per transaction, and the
    originals too where an admin said so."""
    before = datetime.now(UTC) - timedelta(days=TRASH_DAYS)
    # Read once: a change applies from the next run.
    originals = context.records.purge_originals()
    for _ in range(MAX_BATCHES):
        purged = context.records.purge_trash(before, PURGE_BATCH, context.paths.remove_content)
        if originals and purged.contents:
            context.records.remove_originals(purged.contents, context.paths.remove_original)
        if purged.documents < PURGE_BATCH:
            return


def drop_failed_uploads(context: Context) -> None:
    """Delete the uploads that ``store`` refused and the sweep set aside a day ago."""
    for path in context.paths.old_uploads(FAILED_UPLOAD_AGE, FAILED_UPLOAD_LIMIT, "*.failed"):
        with suppress(FileNotFoundError):
            path.unlink()


async def _resize(settings: Settings) -> vector_index.Resize:
    engine = create_engine(settings, statement_timeout_ms=INDEX_TIME_LIMIT_S * 1000)
    try:
        return await vector_index.resize(engine, INDEX_SIZING)
    finally:
        await engine.dispose()


def resize_vector_index(settings: Settings) -> None:
    """Build the vector index again when its table has outgrown it."""
    done = asyncio.run(_resize(settings))
    log.info(
        "vector index: %s (%d vectors, %d lists, %d wanted)",
        done.outcome,
        done.rows,
        done.lists,
        done.wanted,
    )
