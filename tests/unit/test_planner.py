"""The order of the stages, which of them a kind of file goes through, and the task set-up."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from openpapers.pipeline.planner import QUEUES, STAGES, TIME_LIMITS, Facts, Plan, plan


def _walk(facts: Facts) -> tuple[list[str], list[str], str]:
    """Run every stage the planner asks for; the stages run, those skipped, and the end."""
    runs = {"store": "done"}
    ran: list[str] = []
    skipped: list[str] = []
    while True:
        step = plan(runs, facts)
        skipped += step.skip
        runs |= dict.fromkeys(step.skip, "skipped")
        if step.run is None:
            return ran, skipped, step.outcome
        ran.append(step.run)
        runs[step.run] = "done"


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        (Facts("pdf", 3, 0, True), ["analyze", "layout", "chunk", "classify", "embed"]),
        (Facts("pdf", 3, 1, True), ["analyze", "ocr", "layout", "chunk", "classify", "embed"]),
        (
            Facts("office", 2, 0, True),
            ["analyze", "convert", "layout", "chunk", "classify", "embed"],
        ),
        # A spreadsheet's printout has no layout to read: a 608-page one took Docling 11 minutes
        # (GovDocs1 000045.xls). Its chunks come from the engine's lines; its grid is the view.
        (
            Facts("office", 608, 0, True, spreadsheet=True),
            ["analyze", "convert", "chunk", "classify", "embed"],
        ),
        (Facts("image", 1, 1, False), ["analyze", "ocr", "chunk", "classify", "embed"]),
        (Facts("other", 0, 0, True), ["analyze"]),
    ],
)
def test_each_kind_goes_through_its_own_stages(facts: Facts, expected: list[str]) -> None:
    ran, skipped, outcome = _walk(facts)

    assert ran == expected
    assert sorted(ran + skipped) == sorted(STAGES)
    assert outcome == "ready"


@pytest.mark.parametrize(
    ("runs", "expected"),
    [
        ({"store": "running"}, Plan("wait")),
        ({"store": "failed"}, Plan("failed")),
        ({"analyze": "running"}, Plan("wait")),
        ({"analyze": "failed"}, Plan("failed")),
        ({"analyze": "queued"}, Plan("run", run="analyze")),
    ],
)
def test_a_stage_that_is_running_or_failed_holds_the_rest(
    runs: dict[str, str], expected: Plan
) -> None:
    assert plan(runs, Facts("pdf", 1, 0, True)) == expected


def test_a_failed_layout_does_not_stop_the_chunks() -> None:
    runs = {"analyze": "done", "convert": "skipped", "ocr": "skipped", "layout": "failed"}

    assert plan(runs, Facts("pdf", 1, 0, True)) == Plan("run", run="chunk")


def test_every_stage_has_a_queue_and_a_time_limit() -> None:
    assert set(QUEUES) == set(TIME_LIMITS) == {"store", *STAGES}
    assert set(QUEUES.values()) == {"ingest", "cpu", "layout", "ocr", "embed"}


def test_the_tasks_are_registered_by_name_with_the_retry_policy(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENPAPERS_STORE_DIR", str(tmp_path))
    app = importlib.import_module("openpapers.pipeline.celery_app").app
    app.loader.import_default_modules()
    for stage, queue in QUEUES.items():
        name = f"openpapers.pipeline.tasks.{stage}"
        task = app.tasks[name]
        assert app.conf.task_routes[name] == {"queue": queue}
        assert (task.max_retries, task.retry_backoff_max) == (8, 900)
    assert "openpapers.pipeline.tasks.resume_pending" in app.tasks
    assert app.conf.task_acks_late is True
    assert app.conf.worker_prefetch_multiplier == 1
    assert app.conf.broker_transport_options["visibility_timeout"] > max(
        limit.total_seconds() for limit in TIME_LIMITS.values()
    )


def test_an_unknown_format_is_read_as_text_when_tika_is_set_up() -> None:
    ran, skipped, outcome = _walk(Facts("other", 0, 0, True, text_fallback=True))

    assert (ran, outcome) == (["chunk", "embed"], "ready")
    assert sorted(ran + skipped) == sorted(STAGES)
