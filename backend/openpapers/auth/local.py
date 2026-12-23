"""Local accounts: argon2 passwords and limits on attempts.

Provenance: the limits are adapted from OpenSuite's portal/auth/limits.py (commit b724b6f).
"""

from __future__ import annotations

import asyncio
import math
import time
from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.aio.storage import Storage
from limits.aio.strategies import MovingWindowRateLimiter

PER_CLIENT = RateLimitItemPerMinute(5)
OVERALL = RateLimitItemPerHour(30)
PER_LINK_CLIENT = RateLimitItemPerMinute(10)
_MAX_CLIENT_CHARS = 64
_HASHER = PasswordHasher()


def subject_of(login: str) -> str:
    """The ``person.subject`` of a local sign-in name."""
    return f"local:{login.strip().lower()}"


def hash_password(password: str) -> str:
    """An argon2id hash."""
    return _HASHER.hash(password)


@lru_cache(maxsize=1)
def _nobody() -> str:
    # Verified when there is no account, so that an unknown name takes as long as a known one.
    return hash_password("nobody has this password")


def _verify(stored: str | None, password: str) -> bool:
    try:
        _HASHER.verify(stored or _nobody(), password)
    except (VerificationError, InvalidHashError):
        return False
    return stored is not None


async def check_password(stored: str | None, password: str) -> bool:
    """Whether the password matches. Argon2 is slow on purpose: off the event loop."""
    return await asyncio.to_thread(_verify, stored, password)


class LoginLimits:
    """The attempts a client gets: 5 sign-ins a minute (30 an hour for everyone together) and 10
    openings of share links a minute."""

    def __init__(self, storage: Storage) -> None:
        self._limiter = MovingWindowRateLimiter(storage)

    async def _hit(self, limit: RateLimitItem, namespace: str, who: str) -> int | None:
        if await self._limiter.hit(limit, namespace, who):
            return None
        stats = await self._limiter.get_window_stats(limit, namespace, who)
        return max(1, math.ceil(stats.reset_time - time.time()))

    async def hit(self, client: str) -> int | None:
        """Count one sign-in attempt; seconds to wait when it is refused."""
        # In this order, so that a refused client does not use up the household's attempts.
        for limit, who in ((PER_CLIENT, client[:_MAX_CLIENT_CHARS]), (OVERALL, "everyone")):
            wait = await self._hit(limit, "sign-in", who)
            if wait is not None:
                return wait
        return None

    async def open_link(self, client: str) -> int | None:
        """Count one try to open a link; seconds to wait when it is refused."""
        return await self._hit(PER_LINK_CLIENT, "link-open", client[:_MAX_CLIENT_CHARS])
