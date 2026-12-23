"""``GET /v1/status``: counts and codes of the pipeline; no document is named."""

from __future__ import annotations

from pydantic import BaseModel

from .documents import Stage, StageState


class StageCount(BaseModel):
    """Runs of one stage in one state that are not done."""

    stage: Stage
    state: StageState
    count: int


class Failure(BaseModel):
    """Failed runs of one stage with one code."""

    stage: Stage
    error_code: str | None
    count: int


class Status(BaseModel):
    """What the pipeline is doing."""

    counts: list[StageCount]
    failures: list[Failure]
    waiting_gpu: int
