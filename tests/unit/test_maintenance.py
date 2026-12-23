"""The scheduled upkeep: what beat queues, and what each task removes."""

from __future__ import annotations

import importlib
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from api_harness import Harness
from sqlalchemy import text
from sqlalchemy.orm import Session

from openpapers.pipeline import maintenance
from openpapers.pipeline.context import Context
from openpapers.pipeline.paths import StorePaths
from openpapers.repos import audit, links, vector_index


def test_beat_queues_every_task_of_the_plan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENPAPERS_STORE_DIR", str(tmp_path))
    app = importlib.import_module("openpapers.pipeline.celery_app").app
    app.loader.import_default_modules()

    queued = {entry["task"].rsplit(".", 1)[-1]: entry for entry in app.conf.beat_schedule.values()}

    assert set(queued) == {
        "resume_pending",
        "expire_links",
        "prune_audit",
        "resize_vector_index",
        "drop_failed_uploads",
        "backup_database",
        "scan_libraries",
        "ingest_folders",
        "poll_mail",
        "purge_trash",
    }
    for entry in queued.values():
        assert entry["task"] in app.tasks
        assert entry["options"]["expires"] > 0
    assert (
        app.tasks["openpapers.pipeline.tasks.resize_vector_index"].time_limit
        < (app.conf.broker_transport_options["visibility_timeout"])
    )


def test_links_whose_time_is_up_are_ended(harness: Harness) -> None:
    owner, _ = harness.person("ann")
    document, _ = harness.document(owner)
    with harness.engine.begin() as connection:
        for token, expires, revoked in (
            (b"past", "2020-01-02", None),
            (b"live", "2999-01-01", None),
            (b"gone", "2020-01-02", "2020-01-01 00:00:00.000000"),
        ):
            connection.execute(
                text(
                    "INSERT INTO share_link (public_id, document_id, token_sha256, expires_at, "
                    "created_by, created_at, revoked_at) VALUES (:t, :d, :t, :e, :o, :e, :r)"
                ),
                {
                    "t": token,
                    "d": document,
                    "e": f"{expires} 00:00:00.000000",
                    "o": owner,
                    "r": revoked,
                },
            )

    with Session(harness.engine) as session, session.begin():
        assert links.expire(session) == 1

    open_links = harness.rows("SELECT token_sha256 FROM share_link WHERE revoked_at IS NULL")
    assert open_links == [(b"live",)]
    [kept] = harness.rows("SELECT revoked_at FROM share_link WHERE token_sha256 = :t", t=b"gone")
    assert kept[0].startswith("2020-01-01")


def test_old_audit_events_go_a_batch_at_a_time(harness: Harness) -> None:
    with harness.engine.begin() as connection:
        for at in ("2020-01-01", "2020-01-02", "2020-01-03", "2999-01-01"):
            connection.execute(
                text("INSERT INTO audit_event (at, action) VALUES (:at, 'view')"),
                {"at": f"{at} 00:00:00.000000"},
            )
    before = datetime.now(UTC) - timedelta(days=maintenance.AUDIT_DAYS)

    with Session(harness.engine) as session, session.begin():
        assert [audit.prune(session, before, 2), audit.prune(session, before, 2)] == [2, 1]

    assert len(harness.rows("SELECT id FROM audit_event")) == 1


def test_pruning_goes_on_until_a_batch_is_not_full() -> None:
    batches = [maintenance.AUDIT_BATCH, maintenance.AUDIT_BATCH, 3, 99]
    cutoffs: list[datetime] = []

    def prune(before: datetime, limit: int) -> int:
        cutoffs.append(before)
        return batches.pop(0)

    maintenance.prune_audit(
        cast("Context", SimpleNamespace(records=SimpleNamespace(prune_audit=prune)))
    )

    assert batches == [99]
    age = datetime.now(UTC) - cutoffs[0]
    assert timedelta(days=400) <= age < timedelta(days=401)


def test_only_uploads_set_aside_a_day_ago_are_deleted(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    staging.mkdir()
    for name, hours in (("old.failed", 30), ("new.failed", 2), ("old.part", 30)):
        (staging / name).write_bytes(b"x")
        then = time.time() - hours * 3600
        os.utime(staging / name, (then, then))

    maintenance.drop_failed_uploads(cast("Context", SimpleNamespace(paths=StorePaths(tmp_path))))

    assert sorted(p.name for p in staging.iterdir()) == ["new.failed", "old.part"]


@pytest.mark.parametrize(
    ("rows", "lists"),
    [(0, 0), (99_999, 0), (100_000, 200), (2_000_000, 4000), (4_000_000, 8000)],
)
def test_the_lists_follow_vectorchords_sizing(rows: int, lists: int) -> None:
    assert vector_index.wanted_lists(rows, maintenance.INDEX_SIZING) == lists


@pytest.mark.parametrize(
    ("lists", "wanted", "kept"),
    [(0, 0, True), (0, 200, False), (200, 0, False), (200, 399, True), (200, 400, False)],
)
def test_an_index_is_rebuilt_only_when_its_lists_are_far_off(
    lists: int, wanted: int, kept: bool
) -> None:
    assert vector_index.fits(lists, wanted) is kept


def test_the_lists_and_probes_of_an_index_are_read_from_its_options() -> None:
    stored = ["epsilon=1.4", "options=[build.internal]\nlists = [2000]\n"]

    assert (vector_index.lists_of(stored), vector_index.lists_of(None)) == (2000, 0)
    assert (vector_index.probes(2000), vector_index.probes(1)) == (20, 1)


def test_the_worker_runs_as_many_tasks_as_it_has_cpus(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENPAPERS_STORE_DIR", str(tmp_path))
    monkeypatch.setenv("OPENPAPERS_WORKER_CPUS", "3")
    celery_app = importlib.import_module("openpapers.pipeline.celery_app")

    assert celery_app._configuration()["worker_concurrency"] == 3
