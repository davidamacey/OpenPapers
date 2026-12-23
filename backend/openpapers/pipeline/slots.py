"""The one layout slot (plan D6: Docling at concurrency 1), held in Redis.

One worker takes every queue, so a queue of its own cannot limit it. A redis-py ``Lock`` expires by
itself when its holder dies (``Redis.lock``, redis-py 7.4).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager, suppress

from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import LockError
from redis.exceptions import TimeoutError as RedisTimeoutError

from ..clients.errors import Busy, Transient


@contextmanager
def single_slot(redis: Redis, name: str, *, hold_s: int) -> Iterator[None]:
    """Hold the slot for the block; :class:`Busy` when somebody else holds it."""
    lock = redis.lock(name, timeout=hold_s)
    try:
        taken = lock.acquire(blocking=False)
    except (RedisConnectionError, RedisTimeoutError) as error:
        raise Transient("redis_unavailable") from error
    if not taken:
        raise Busy("layout_busy")
    try:
        yield
    finally:
        # Expired, or the broker went away: the key goes by itself.
        with suppress(LockError, RedisConnectionError, RedisTimeoutError):
            lock.release()
