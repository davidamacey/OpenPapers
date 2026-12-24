"""What the pipeline is doing: counts by stage and state, and the codes of what failed.

For the API's routes, which hold an ``AsyncSession``; the statements are the pipeline's own, run
with ``AsyncSession.run_sync``
(https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#running-synchronous-methods-and-functions-under-asyncio).
Counts and codes only: no document is named, so nothing here depends on who asks.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ..repos import processing


@dataclass(frozen=True)
class StageCount:
    """Runs of one stage that are not done."""

    stage: str
    state: str
    count: int


@dataclass(frozen=True)
class Failure:
    """Failed runs of one stage with one code."""

    stage: str
    error_code: str | None
    count: int


@dataclass(frozen=True)
class PipelineStatus:
    """The answer of ``GET /v1/status``."""

    counts: list[StageCount]
    failures: list[Failure]
    waiting_gpu: int


def _status(session: Session) -> PipelineStatus:
    counts = [StageCount(*row) for row in processing.open_counts(session)]
    return PipelineStatus(
        counts=counts,
        failures=[Failure(*row) for row in processing.failure_counts(session)],
        waiting_gpu=sum(c.count for c in counts if c.state == "waiting_gpu"),
    )


async def pipeline_status(session: AsyncSession) -> PipelineStatus:
    return await session.run_sync(_status)
