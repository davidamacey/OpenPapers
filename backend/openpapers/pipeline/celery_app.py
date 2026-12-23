"""The Celery application (plan 10.2 and 10.4).

``celery -A openpapers.pipeline.celery_app worker -Q ingest,cpu,layout,ocr,embed`` and
``... beat``. The settings are read when the configuration is first used, not at import, so that
the API can name tasks without a broker.

Provenance: the shape of OpenSuite's portal/sync/celery_app.py (commit 4752f1a).
"""

from __future__ import annotations

from typing import Any

from celery import Celery
from celery.schedules import crontab

from ..settings import Settings
from .planner import QUEUES, TIME_LIMITS

TASKS = "openpapers.pipeline.tasks"
RESUME_TASK = f"{TASKS}.resume_pending"
RESUME_EVERY_S = 60
# The upkeep of plan 10.4 (``maintenance``), by name, and when each runs (UTC). Times of day and
# not intervals: an interval starts again with every restart of beat
# (https://docs.celeryq.dev/en/v5.7.0/userguide/periodic-tasks.html).
MAINTENANCE = {
    "expire_links": crontab(minute=17),
    "backup_database": crontab(hour=2, minute=15),
    "prune_audit": crontab(hour=3, minute=5),
    "purge_trash": crontab(hour=3, minute=15),
    "resize_vector_index": crontab(hour=3, minute=30),
    "drop_failed_uploads": crontab(hour=4, minute=0),
}
MAINTENANCE_EXPIRES_S = 3600
# The sources (plan 10.4): their queues, and how often the two that are not settings run.
SOURCE_QUEUES = {
    "scan_libraries": "ingest",
    "scan_source": "ingest",
    "ingest_folders": "ingest",
    "poll_mail": "mail",
}
# The scanner folder and this minute's share of the library backfill.
INGEST_EVERY_S = 60
POLL_MAIL_EVERY_S = 300
# Longer than any task's hard limit and any retry countdown, or Redis hands it out twice.
VISIBILITY_TIMEOUT_S = int(max(TIME_LIMITS.values()).total_seconds()) + 3600


def stage_task(stage: str) -> str:
    """The name a stage's task is queued under."""
    return f"{TASKS}.{stage}"


def _configuration() -> dict[str, Any]:
    settings = Settings()
    routes = {stage_task(stage): {"queue": queue} for stage, queue in QUEUES.items()}
    routes |= {RESUME_TASK: {"queue": "ingest"}}
    routes |= {f"{TASKS}.{name}": {"queue": "cpu"} for name in MAINTENANCE}
    upkeep = {
        name: {
            "task": f"{TASKS}.{name}",
            "schedule": when,
            "options": {"expires": MAINTENANCE_EXPIRES_S},
        }
        for name, when in MAINTENANCE.items()
    }
    every = {
        "scan_libraries": settings.scan_interval_s,
        "ingest_folders": INGEST_EVERY_S,
        "poll_mail": POLL_MAIL_EVERY_S,
    }
    routes |= {f"{TASKS}.{name}": {"queue": queue} for name, queue in SOURCE_QUEUES.items()}
    sources = {
        name: {"task": f"{TASKS}.{name}", "schedule": s, "options": {"expires": s}}
        for name, s in every.items()
    }
    return {
        "broker_url": settings.redis_url,
        "worker_concurrency": settings.worker_cpus,
        "task_acks_late": True,
        "worker_prefetch_multiplier": 1,
        "task_ignore_result": True,
        "broker_connection_retry_on_startup": True,
        "broker_transport_options": {"visibility_timeout": VISIBILITY_TIMEOUT_S},
        "task_routes": routes,
        # A tick that no worker took before the next one is dropped, so none pile up.
        "beat_schedule": {
            "resume": {
                "task": RESUME_TASK,
                "schedule": RESUME_EVERY_S,
                "options": {"expires": RESUME_EVERY_S},
            },
            **upkeep,
            **sources,
        },
    }


app = Celery("openpapers", include=[TASKS])
app.add_defaults(_configuration)
