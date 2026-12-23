"""Running a stage once: claim it, do it, record how it went, move on (plan 10.1 and 10.2)."""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping

from ..clients.errors import Permanent, StepError, Transient
from .context import Context
from .flow import advance
from .planner import MAX_ATTEMPTS, STAGES, TIME_LIMITS
from .rows import DONE, BlobFacts, Outcome
from .stages import HANDLERS
from .stages.store import consume

# At most this many blobs are looked at per resume pass; the next pass takes the rest.
RESUME_LIMIT = 500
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


def resume(context: Context) -> None:
    """Queue again what waits: new and failed blobs with attempts left, and abandoned stages."""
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
