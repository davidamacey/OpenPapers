"""The Celery application (plan 10.2 and 10.4).

``celery -A openpapers.pipeline.celery_app worker -Q ingest,cpu,layout,ocr,embed`` and
``... beat``. The settings are read when the configuration is first used, not at import, so that
the API can name tasks without a broker.

Provenance: the shape of OpenSuite's portal/sync/celery_app.py (commit 4752f1a).
"""

from __future__ import annotations

from typing import Any

from celery import Celery

from ..settings import Settings
from .planner import QUEUES, TIME_LIMITS

TASKS = "openpapers.pipeline.tasks"
RESUME_TASK = f"{TASKS}.resume_pending"
RESUME_EVERY_S = 60
# Longer than any task's hard limit and any retry countdown, or Redis hands it out twice.
VISIBILITY_TIMEOUT_S = int(max(TIME_LIMITS.values()).total_seconds()) + 3600


def stage_task(stage: str) -> str:
    """The name a stage's task is queued under."""
    return f"{TASKS}.{stage}"


def _configuration() -> dict[str, Any]:
    routes = {stage_task(stage): {"queue": queue} for stage, queue in QUEUES.items()}
    routes |= {RESUME_TASK: {"queue": "ingest"}}
    return {
        "broker_url": Settings().redis_url,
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
            }
        },
    }


app = Celery("openpapers", include=[TASKS])
app.add_defaults(_configuration)
