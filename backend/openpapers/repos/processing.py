"""``processing_run``: one row per blob and stage (plan 10.1)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import timedelta

from sqlalchemy import (
    ColumnElement,
    Executable,
    Select,
    and_,
    delete,
    func,
    literal_column,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..pipeline.rows import Outcome
from ._pipeline_tables import processing_run as run

# A run that another worker may take over: it waits for a retry, a GPU, or it failed.
_CLAIMABLE = ("queued", "failed", "waiting_gpu")
# Written into the SQL, not bound: a generic plan cannot match a bound value to a partial index
# (https://www.postgresql.org/docs/18/indexes-partial.html).
_NOT_DONE = run.c.state != literal_column("'done'")
_FAILED = run.c.state == literal_column("'failed'")


def _stale(limits: Mapping[str, timedelta]) -> ColumnElement[bool]:
    """Runs that have been ``running`` or ``queued`` longer than their stage can take."""
    return and_(
        run.c.state.in_(("running", "queued")),
        or_(
            *(
                and_(run.c.stage == stage, run.c.started_at < func.now() - limit)
                for stage, limit in limits.items()
            )
        ),
    )


def claim_statement(blob_id: int, stage: str, stale_after: timedelta) -> Executable:
    """Q-stage-upsert: unique ``processing_run (blob_id, stage)``."""
    taken = insert(run).values(
        blob_id=blob_id, stage=stage, state="running", attempts=1, started_at=func.now()
    )
    return taken.on_conflict_do_update(
        index_elements=[run.c.blob_id, run.c.stage],
        set_={
            "state": "running",
            "attempts": run.c.attempts + 1,
            "started_at": func.now(),
            "finished_at": None,
            "error_code": None,
        },
        where=or_(
            run.c.state.in_(_CLAIMABLE),
            and_(run.c.state == "running", run.c.started_at < func.now() - stale_after),
        ),
    ).returning(run.c.id)


def claim(session: Session, blob_id: int, stage: str, stale_after: timedelta) -> bool:
    """Take the stage for this worker; false when it is done or somebody is at it."""
    return session.execute(claim_statement(blob_id, stage, stale_after)).first() is not None


def finish(session: Session, blob_id: int, stage: str, outcome: Outcome) -> None:
    """Q-stage-upsert. A permanent failure uses up all the attempts."""
    values: dict[str, object] = {"state": outcome.state, "error_code": outcome.error_code}
    if outcome.attempts is not None:
        values["attempts"] = outcome.attempts
    made = insert(run).values(blob_id=blob_id, stage=stage, finished_at=func.now(), **values)
    session.execute(
        made.on_conflict_do_update(
            index_elements=[run.c.blob_id, run.c.stage],
            set_={**values, "finished_at": func.now()},
        )
    )


def skip(session: Session, blob_id: int, stages: Sequence[str]) -> None:
    """Q-stage-upsert, one statement for every stage that does not apply."""
    made = insert(run).values(
        [{"blob_id": blob_id, "stage": stage, "state": "skipped"} for stage in stages]
    )
    session.execute(made.on_conflict_do_nothing(index_elements=[run.c.blob_id, run.c.stage]))


def runs_statement(blob_id: int) -> Select[str, str, str | None]:
    """Q-stage-upsert: the leading column of ``processing_run (blob_id, stage)``."""
    return select(run.c.stage, run.c.state, run.c.error_code).where(run.c.blob_id == blob_id)


def runs(session: Session, blob_id: int) -> list[tuple[str, str, str | None]]:
    """``(stage, state, error_code)`` of a blob."""
    return [(r.stage, r.state, r.error_code) for r in session.execute(runs_statement(blob_id))]


def reset(session: Session, blob_id: int, stages: Sequence[str]) -> None:
    """Forget stages so that they run again. Q-stage-upsert."""
    session.execute(delete(run).where(run.c.blob_id == blob_id, run.c.stage.in_(stages)))


def revive(
    session: Session, blob_id: int, max_attempts: int, limits: Mapping[str, timedelta]
) -> None:
    """Failed stages with attempts left, and abandoned ones, wait to run again. Q-stage-upsert."""
    session.execute(
        update(run)
        .where(
            run.c.blob_id == blob_id,
            or_(and_(run.c.state == "failed", run.c.attempts < max_attempts), _stale(limits)),
        )
        .values(state="queued", started_at=func.now())
    )


def stale_statement(limits: Mapping[str, timedelta], limit: int) -> Select[int]:
    """Q-status: partial ``processing_run (state, stage) WHERE state <> 'done'``."""
    return select(run.c.blob_id).where(_NOT_DONE, _stale(limits)).distinct().limit(limit)


def stale_blobs(session: Session, limits: Mapping[str, timedelta], limit: int) -> list[int]:
    """Blobs with a stage whose worker has gone."""
    return list(session.scalars(stale_statement(limits, limit)))


def open_counts_statement() -> Select[str, str, int]:
    """Q-status: partial ``processing_run (state, stage) WHERE state <> 'done'``."""
    return (
        select(run.c.stage, run.c.state, func.count())
        .where(_NOT_DONE)
        .group_by(run.c.state, run.c.stage)
    )


def open_counts(session: Session) -> list[tuple[str, str, int]]:
    """``(stage, state, how many)`` of everything that is not done."""
    return [(r[0], r[1], r[2]) for r in session.execute(open_counts_statement())]


def failure_counts_statement() -> Select[str, str | None, int]:
    """Q-status: the ``state = 'failed'`` part of the same partial index."""
    return (
        select(run.c.stage, run.c.error_code, func.count())
        .where(_NOT_DONE, _FAILED)
        .group_by(run.c.stage, run.c.error_code)
    )


def failure_counts(session: Session) -> list[tuple[str, str | None, int]]:
    """``(stage, error code, how many)``: codes only, no document is named."""
    return [(r[0], r[1], r[2]) for r in session.execute(failure_counts_statement())]
