"""Handing work to the worker. Tasks are named by string: the API imports no pipeline code."""

from __future__ import annotations

import asyncio
from typing import Any, Protocol

from celery import Celery

from .settings import Settings

STORE_TASK = "openpapers.pipeline.tasks.store"
INGEST_QUEUE = "ingest"

_TIMEOUT_S = 2.0
_RETRY_POLICY = {"max_retries": 2, "interval_start": 0.1, "interval_step": 0.2, "interval_max": 0.5}


class QueueUnavailable(Exception):
    """The broker did not take the task."""


class TaskQueue(Protocol):
    """Where the API leaves work."""

    async def send(self, name: str, kwargs: dict[str, Any], *, queue: str) -> None:
        """Queue one task."""


class CeleryQueue:
    """:class:`TaskQueue` on the Celery broker."""

    def __init__(self, settings: Settings) -> None:
        self._app = Celery(broker=settings.redis_url)
        self._app.conf.update(
            broker_connection_timeout=_TIMEOUT_S,
            broker_transport_options={
                "socket_timeout": _TIMEOUT_S,
                "socket_connect_timeout": _TIMEOUT_S,
            },
        )

    def _send(self, name: str, kwargs: dict[str, Any], queue: str) -> None:
        self._app.send_task(
            name,
            kwargs=kwargs,
            queue=queue,
            ignore_result=True,
            retry=True,
            retry_policy=_RETRY_POLICY,
        )

    async def send(self, name: str, kwargs: dict[str, Any], *, queue: str) -> None:
        """Publish off the event loop; the client library blocks."""
        try:
            await asyncio.to_thread(self._send, name, kwargs, queue)
        except Exception as error:
            raise QueueUnavailable(type(error).__name__) from error

    def close(self) -> None:
        """Release the broker connections."""
        self._app.close()
