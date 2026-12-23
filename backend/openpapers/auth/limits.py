"""Rate limits of the API: one way to count, and the buckets of service tokens."""

from __future__ import annotations

import math
import time

from limits import RateLimitItem, RateLimitItemPerMinute
from limits.aio.storage import Storage
from limits.aio.strategies import MovingWindowRateLimiter

# A feed importing a whole library, or a chat that searches and then reads.
PER_TOKEN = RateLimitItemPerMinute(1200)
PER_PERSON = RateLimitItemPerMinute(120)
# Refusals written to the audit log: a wrong setting must not fill the table.
RECORDED_REFUSALS = RateLimitItemPerMinute(10)


async def wait_for(limiter: MovingWindowRateLimiter, limit: RateLimitItem, *who: str) -> int | None:
    """Count one request; seconds to wait when it is over the limit."""
    if await limiter.hit(limit, *who):
        return None
    stats = await limiter.get_window_stats(limit, *who)
    return max(1, math.ceil(stats.reset_time - time.time()))


class ServiceLimits:
    """A bucket for each token, and one for each person a token reads for."""

    def __init__(self, storage: Storage) -> None:
        self._limiter = MovingWindowRateLimiter(storage)

    async def token(self, token_id: int) -> int | None:
        """Count one request of the token; seconds to wait when it is refused."""
        return await wait_for(self._limiter, PER_TOKEN, "service", str(token_id))

    async def person(self, token_id: int, person_id: int) -> int | None:
        """Count one request the token makes for one person."""
        return await wait_for(
            self._limiter, PER_PERSON, "service-person", str(token_id), str(person_id)
        )

    async def may_record(self, token_id: int) -> bool:
        """Whether this token's refusal still goes into the audit log."""
        return await self._limiter.hit(RECORDED_REFUSALS, "service-refused", str(token_id))
