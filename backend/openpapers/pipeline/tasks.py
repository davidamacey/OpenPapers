"""The Celery tasks: thin names over ``runner``. Task names are ``openpapers.pipeline.tasks.*``.

Transient errors are retried with exponential backoff, at most ``MAX_RETRIES`` times and 900 s
apart (https://docs.celeryq.dev/en/v5.7.0/userguide/tasks.html); permanent ones, bad credentials
among them, are recorded and not retried.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from celery import Task

from ..clients.errors import Transient
from ..settings import Settings
from . import backup, maintenance, runner
from .celery_app import RESUME_TASK, TASKS, app, stage_task
from .context import Context, build_context
from .planner import MAX_RETRIES, STAGES, TIME_LIMITS

RETRY_BACKOFF_MAX_S = 900
# The soft limit leaves the task this long to record that it ran out of time.
GRACE_S = 60


@cache
def get_context() -> Context:
    """One per worker process, built after the fork."""

    def enqueue(stage: str, blob_id: int, *, delay_s: int = 0) -> None:
        app.send_task(stage_task(stage), args=[blob_id], countdown=delay_s or None)

    return build_context(Settings(), enqueue)


def _options(stage: str) -> dict[str, Any]:
    limit = int(TIME_LIMITS[stage].total_seconds())
    return {
        "name": stage_task(stage),
        "bind": True,
        "autoretry_for": (Transient,),
        "retry_backoff": True,
        "retry_backoff_max": RETRY_BACKOFF_MAX_S,
        "max_retries": MAX_RETRIES,
        "time_limit": limit,
        "soft_time_limit": limit - GRACE_S,
    }


def _final(task: Task[Any, Any]) -> bool:
    return task.request.retries >= MAX_RETRIES


def store(self: Task[Any, Any], sha256: str, staged: str | None, reprocess: bool = False) -> None:
    """Queued by the API (``queue.STORE_TASK``): after an upload, ``staging/<staged>`` holds the
    blob's bytes; with ``reprocess`` there is no file and the blob is processed again."""
    context = get_context()
    if reprocess:
        runner.reprocess(context, sha256)
    elif staged is not None:
        runner.store_upload(context, sha256, staged, final_attempt=_final(self))


app.task(**_options("store"))(store)


def _define(stage: str) -> None:
    def run(self: Task[Any, Any], blob_id: int) -> None:
        runner.run_stage(get_context(), blob_id, stage, final_attempt=_final(self))

    app.task(**_options(stage))(run)


for _stage in STAGES:
    _define(_stage)


@app.task(name=RESUME_TASK)
def resume_pending() -> None:
    runner.resume(get_context())


@app.task(name=f"{TASKS}.expire_links")
def expire_links() -> None:
    maintenance.expire_links(get_context())


@app.task(name=f"{TASKS}.prune_audit")
def prune_audit() -> None:
    maintenance.prune_audit(get_context())


@app.task(name=f"{TASKS}.drop_failed_uploads")
def drop_failed_uploads() -> None:
    maintenance.drop_failed_uploads(get_context())


@app.task(
    name=f"{TASKS}.backup_database",
    time_limit=backup.TIME_LIMIT_S + GRACE_S,
    soft_time_limit=backup.TIME_LIMIT_S + GRACE_S // 2,
)
def backup_database() -> None:
    backup.backup_database(Settings())


@app.task(
    name=f"{TASKS}.resize_vector_index",
    time_limit=maintenance.INDEX_TIME_LIMIT_S,
    soft_time_limit=maintenance.INDEX_TIME_LIMIT_S - GRACE_S,
)
def resize_vector_index() -> None:
    maintenance.resize_vector_index(Settings())
