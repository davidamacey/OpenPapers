"""Running a stage once: claim it, do it, record how it went, move on (plan 10.1 and 10.2)."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path

from ..clients.errors import Busy, Permanent, StepError, Transient, Waiting
from .context import Context
from .flow import advance
from .planner import MAX_ATTEMPTS, STAGES, TIME_LIMITS
from .rows import DONE, BlobFacts, Outcome
from .stages import HANDLERS
from .stages.store import consume

# At most this many blobs are looked at per resume pass; the next pass takes the rest.
RESUME_LIMIT = 500
# How long a stage waits before it asks for a taken slot again.
BUSY_DELAY_S = 30
# How long a stage waits before it looks at a reserved or unavailable graphics card again.
GPU_DELAY_S = 600
# An upload writes all the time it arrives: an hour without a byte means it has ended.
STAGING_AGE = timedelta(hours=1)
STAGING_LIMIT = 100
_FINISHED = ("done", "skipped")

Handler = Callable[[Context, BlobFacts], None]

log = logging.getLogger(__name__)


def _failed(context: Context, blob_id: int, stage: str, state: str, error: StepError) -> None:
    attempts = MAX_ATTEMPTS if isinstance(error, Permanent) else None
    context.records.finish(blob_id, stage, Outcome(state, error.code, attempts))
    log.warning("blob %d stage %s %s: %s", blob_id, stage, state, error.code)


def run_stage(
    context: Context,
    blob_id: int,
    stage: str,
    *,
    final_attempt: bool = False,
    handler: Handler | None = None,
) -> None:
    """Run a stage of a blob. A stage that is done does nothing again.

    A ``handler`` of the caller's own runs even then (``store`` has an upload to consume). A
    transient error is raised for Celery to retry, until ``final_attempt``.
    """
    records = context.records
    blob = records.blob(blob_id)
    if blob is None:
        return
    done = records.runs(blob_id).get(stage) in _FINISHED
    if not done and not records.claim(blob_id, stage, TIME_LIMITS[stage]):
        return
    if done and handler is None:
        # A redelivery after the work was saved but before the next stage was queued.
        advance(context, blob_id)
        return
    handled = False
    try:
        (handler or HANDLERS[stage])(context, blob)
        handled = True
    except Busy:
        handled = True
        records.postpone(blob_id, stage)
        context.enqueue(stage, blob_id, delay_s=BUSY_DELAY_S)
        return
    except Waiting as error:
        handled = True
        # Waiting spends no attempt: give the claim back, then say what is waited for.
        records.postpone(blob_id, stage)
        records.finish(blob_id, stage, Outcome("waiting_gpu", error.code))
        context.enqueue(stage, blob_id, delay_s=GPU_DELAY_S)
        return
    except Permanent as error:
        handled = True
        _failed(context, blob_id, stage, "failed", error)
    except Transient as error:
        handled = True
        _failed(context, blob_id, stage, "failed" if final_attempt else "queued", error)
        if not final_attempt:
            raise
    else:
        records.finish(blob_id, stage, DONE)
    finally:
        if not handled:
            records.finish(blob_id, stage, Outcome("failed", "internal"))
            records.set_state(blob_id, "failed")
    advance(context, blob_id)


def store_upload(
    context: Context, sha256: str, staged: str, *, final_attempt: bool = False
) -> None:
    """The ``store`` stage of one upload; the staging file is consumed every time."""
    records = context.records
    blob = records.blob_by_sha256(bytes.fromhex(sha256))
    if blob is None:
        # The upload was taken back: nothing holds these bytes.
        context.paths.staging(staged).unlink(missing_ok=True)
        return
    if blob.state == "failed":
        # Somebody sent the file again: what failed gets another go.
        records.reset(blob.id, _failed_stages(records.runs(blob.id)))

    def handler(context: Context, blob: BlobFacts) -> None:
        consume(context, blob, staged)

    run_stage(context, blob.id, "store", final_attempt=final_attempt, handler=handler)


def _failed_stages(runs: Mapping[str, str]) -> list[str]:
    return [stage for stage, state in runs.items() if state == "failed"]


def _sweep(context: Context, upload: Path) -> None:
    with upload.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").digest()
    records = context.records
    blob = records.blob_by_sha256(sha256)
    if blob is None:
        upload.unlink(missing_ok=True)
        return
    stored = records.runs(blob.id).get("store")
    if stored == "failed":
        # Its time to be kept counts from now, not from when it arrived.
        upload.touch()
        upload.rename(upload.with_suffix(".failed"))
    elif stored != "done":
        store_upload(context, blob.hex, upload.name)
    elif context.paths.blob(blob.hex).exists():
        upload.unlink(missing_ok=True)


def sweep_staging(context: Context) -> None:
    """What uploads left in ``staging/``: store those whose task was lost, remove the leftovers.

    A file that may be the only copy of bytes a document names is not deleted: one whose ``store``
    failed is set aside as ``.failed``.
    """
    for upload in context.paths.old_uploads(STAGING_AGE, STAGING_LIMIT):
        try:
            _sweep(context, upload)
        except FileNotFoundError:
            continue  # Its own task, or another pass, took it.
        except Transient as error:
            log.warning("a waiting upload could not be stored: %s", error.code)


def resume(context: Context) -> None:
    """Queue again what waits: uploads left in staging, new and failed blobs with attempts left,
    and abandoned stages."""
    sweep_staging(context)
    records = context.records
    waiting = records.pending_blobs(MAX_ATTEMPTS, RESUME_LIMIT)
    waiting += records.stale_blobs(TIME_LIMITS, RESUME_LIMIT)
    for blob_id in dict.fromkeys(waiting):
        blob = records.blob(blob_id)
        # An upload whose store task has not run yet has nothing to work on.
        if blob is None or not context.paths.blob(blob.hex).exists():
            continue
        records.revive(blob_id, MAX_ATTEMPTS, TIME_LIMITS)
        advance(context, blob_id)


def reprocess(context: Context, sha256: str) -> None:
    """Run again from the first stage that failed, or else from ``analyze``."""
    records = context.records
    blob = records.blob_by_sha256(bytes.fromhex(sha256))
    # Without the stored bytes there is nothing to run on.
    if blob is None or not context.paths.blob(blob.hex).exists():
        return
    failed = _failed_stages(records.runs(blob.id))
    first = next((i for i, stage in enumerate(STAGES) if stage in failed), 0)
    records.reset(blob.id, STAGES[first:])
    records.finish(blob.id, "store", DONE)
    records.set_state(blob.id, "processing")
    advance(context, blob.id)
