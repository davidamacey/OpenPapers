"""What one API process holds: the pool, Redis, the queue and the rate limits.

Provenance: adapted from OpenSuite's portal/resources.py (commit b724b6f).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from limits.aio.storage import RedisStorage
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .auth.limits import ServiceLimits
from .auth.local import LoginLimits
from .auth.sessions import KeyValue, Sessions, Tokens
from .db.session import create_engine, session_factory
from .errors import PapersError, not_ready
from .queue import CeleryQueue, TaskQueue
from .repos import health
from .settings import Settings

log = logging.getLogger(__name__)

REDIS_TIMEOUT_S = 2.0
# Database 0 is the broker's (plan section 8).
SESSION_REDIS_DB = 1
_READY_TIMEOUT_S = 3.0
# How long a guest reads after opening a share link.
LINK_SESSION_S = 3600


@dataclass
class Resources:
    """Shared clients. Nothing connects until first use."""

    settings: Settings
    sessions_db: Callable[[], AbstractAsyncContextManager[AsyncSession]]
    redis: KeyValue
    queue: TaskQueue
    logins: LoginLimits
    services: ServiceLimits

    @property
    def sessions(self) -> Sessions:
        """The sign-in sessions."""
        return Sessions(self.redis, self.settings)

    @property
    def link_sessions(self) -> Tokens:
        """The guests' sessions: a token stands for one link."""
        secret = self.settings.link_secret
        return Tokens(self.redis, secret, "openpapers:link:", LINK_SESSION_S)

    async def check_ready(self) -> None:
        """503 until the database, Redis and the store answer."""
        try:
            async with asyncio.timeout(_READY_TIMEOUT_S):
                async with self.sessions_db() as session:
                    await health.ping(session)
                await self.redis.get("openpapers:ready")
                if not await asyncio.to_thread(self.settings.store_dir.is_dir):
                    raise not_ready()
        except (OSError, TimeoutError, RedisError, SQLAlchemyError, PapersError) as error:
            log.warning("not ready: %s", type(error).__name__)
            raise not_ready() from None


def session_redis_url(url: str) -> str:
    """``redis_url`` with the database of sessions and limits."""
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"/{SESSION_REDIS_DB}"))


@asynccontextmanager
async def build_resources(settings: Settings) -> AsyncIterator[Resources]:
    """Build the clients and close them at the end."""
    engine = create_engine(settings)
    redis = Redis.from_url(
        session_redis_url(settings.redis_url),
        socket_connect_timeout=REDIS_TIMEOUT_S,
        socket_timeout=REDIS_TIMEOUT_S,
    )
    queue = CeleryQueue(settings)
    options: dict[str, Any] = {"connection_pool": redis.connection_pool}
    storage = RedisStorage("async+redis://", implementation="redispy", **options)
    try:
        yield Resources(
            settings,
            session_factory(engine),
            redis,
            queue,
            LoginLimits(storage),
            ServiceLimits(storage),
        )
    finally:
        queue.close()
        await redis.aclose()
        await engine.dispose()
