"""The ``ocr`` stage's engine switch: waiting for a graphics card, and the fallback."""

from __future__ import annotations

import os
import sys
import time
from datetime import timedelta
from pathlib import Path
from typing import cast

import pytest
from sqlalchemy.orm import Session
from test_stages import FakeEngine, MemoryRecords, Queue, _blob, _context

from openpapers import ocr_plugin
from openpapers.clients import backends, gpu_lease
from openpapers.clients.errors import Waiting
from openpapers.pipeline import runner
from openpapers.pipeline.context import Context, OcrGate, build_context
from openpapers.pipeline.planner import Facts, plan
from openpapers.pipeline.rows import PageRow
from openpapers.repos import blobs, processing
from openpapers.settings import Settings


class Reader:
    """An OCR backend that writes the PDF, or raises what it was given."""

    def __init__(self, raises: Exception | None = None) -> None:
        self.calls = 0
        self.raises = raises

    def __call__(self, source: Path, target: Path, *, image: bool, pages: int) -> None:
        self.calls += 1
        if self.raises:
            raise self.raises
        target.write_bytes(b"%PDF-1.7 read")


class Setup:
    def __init__(
        self,
        tmp_path: Path,
        *,
        reserved: bool = False,
        single: bool = False,
        hours: float = 12,
        raises: Exception | None = None,
    ) -> None:
        self.records = MemoryRecords(_blob())
        self.records.states[1, "store"] = "done"
        self.records.page_rows[1] = [PageRow(1, 600.0, 800.0, 0, "none", "pending")]
        self.queued = Queue()
        self.primary = Reader(raises)
        self.fallback = Reader()
        self.asked = 0
        engine = FakeEngine()
        self.context: Context = _context(tmp_path, self.records, engine, self.queued)
        blob = self.context.paths.blob(self.records.blobs[1].hex)
        blob.parent.mkdir(parents=True)
        blob.write_bytes(b"%PDF-1.7")

        def card() -> bool:
            self.asked += 1
            return reserved

        self.context.ocr = self.primary
        self.context.ocr_fallback = self.fallback
        self.context.ocr_gate = OcrGate(card, lambda _: single, timedelta(hours=hours))
        self.marker = self.context.paths.derived(self.records.blobs[1].hex, 1) / "ocr_waiting"

    def run(self) -> None:
        runner.run_stage(self.context, 1, "ocr")

    @property
    def state(self) -> str:
        return self.records.states[1, "ocr"]


def test_a_reserved_card_makes_the_stage_wait_ten_minutes_and_spends_no_attempt(
    tmp_path: Path,
) -> None:
    setup = Setup(tmp_path, reserved=True)

    setup.run()
    setup.run()

    assert setup.state == "waiting_gpu"
    assert setup.records.errors[1, "ocr"] == "gpu_reserved"
    assert setup.records.attempts[1, "ocr"] == 0
    assert setup.queued == [("ocr", 1), ("ocr", 1)]
    assert setup.queued.delays == [600, 600]
    assert (setup.primary.calls, setup.fallback.calls) == (0, 0)


def test_a_service_that_is_unavailable_makes_the_stage_wait(tmp_path: Path) -> None:
    setup = Setup(tmp_path, raises=Waiting("openprocessor_unavailable"))

    setup.run()

    assert setup.state == "waiting_gpu"
    assert setup.queued.delays == [600]
    assert setup.marker.exists()
    assert setup.fallback.calls == 0


def test_a_wait_longer_than_the_limit_is_read_by_tesseract(tmp_path: Path) -> None:
    setup = Setup(tmp_path, reserved=True)
    setup.run()
    began = time.time() - 13 * 3600
    os.utime(setup.marker, (began, began))

    setup.run()

    assert setup.state == "done"
    assert (setup.primary.calls, setup.fallback.calls) == (0, 1)
    assert not setup.marker.exists()


def test_waiting_again_does_not_start_the_wait_again(tmp_path: Path) -> None:
    setup = Setup(tmp_path, reserved=True)
    setup.run()
    began = time.time() - 3600
    os.utime(setup.marker, (began, began))

    setup.run()

    assert setup.marker.stat().st_mtime == pytest.approx(began, abs=1)


def test_no_waiting_allowed_means_tesseract_at_once_when_the_card_is_reserved(
    tmp_path: Path,
) -> None:
    setup = Setup(tmp_path, reserved=True, hours=0)

    setup.run()

    assert setup.state == "done"
    assert (setup.primary.calls, setup.fallback.calls) == (0, 1)


def test_a_single_upload_is_read_at_once_without_asking_about_the_card(tmp_path: Path) -> None:
    setup = Setup(tmp_path, reserved=True, single=True)

    setup.run()

    assert setup.state == "done"
    assert (setup.primary.calls, setup.asked) == (1, 0)


def test_tesseract_removes_the_scores_an_earlier_engine_left(tmp_path: Path) -> None:
    setup = Setup(tmp_path, reserved=True, hours=0)
    stale = setup.marker.with_name(ocr_plugin.SIDECAR)
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(b"old")

    setup.run()

    assert not stale.exists()


def test_a_waiting_stage_is_waited_for_and_revived_only_when_its_task_is_lost() -> None:
    assert plan({"store": "done", "analyze": "done", "ocr": "waiting_gpu"},
                Facts("pdf", 1, 1, False)).outcome == "wait"  # fmt: skip
    statement = processing.stale_statement({"ocr": timedelta(hours=6)}, 10)
    assert "waiting_gpu" in statement.compile().params["state_1"]


def _lease(tmp_path: Path, body: str) -> str:
    script = tmp_path / "status.py"
    script.write_text(body, encoding="utf-8")
    return f"{sys.executable} {script}"


_STATUS = 'print(\'{"gpus":[{"gpu":0,"reserved_by":null},{"gpu":2,"reserved_by":"other"}]}\')'


@pytest.mark.parametrize(
    ("gpus", "reserved"),
    [((0,), False), ((2,), True), ((5,), True), ((2, 0), False), ((2, 5), True)],
)
def test_the_cards_are_reserved_when_the_lease_status_says_every_one_is_or_does_not_know_it(
    tmp_path: Path, gpus: tuple[int, ...], reserved: bool
) -> None:
    # OpenProcessor can serve from any card it lists: OCR waits only when none of them is free.
    assert gpu_lease.reserved(_lease(tmp_path, _STATUS), gpus) is reserved


def test_the_cards_are_read_as_a_comma_list(tmp_path: Path) -> None:
    assert _settings(tmp_path, openprocessor_gpus="1, 2").openprocessor_gpus == [1, 2]
    assert _settings(tmp_path).openprocessor_gpus == [1, 2]


@pytest.mark.parametrize("body", ["raise SystemExit(1)", "print('not json')", "print('{}')"])
def test_a_status_that_cannot_be_read_counts_as_reserved(tmp_path: Path, body: str) -> None:
    assert gpu_lease.reserved(_lease(tmp_path, body), (0,)) is True


def test_no_status_command_means_no_check_and_a_missing_one_counts_as_reserved() -> None:
    assert gpu_lease.reserved("", (0,)) is False
    assert gpu_lease.reserved("/nonexistent/gpu_lease status --json", (0,)) is True


def _settings(tmp_path: Path, **values: object) -> Settings:
    return Settings.model_validate({"store_dir": tmp_path, **values})


class _Rows:
    def __init__(self, rows: list[tuple[int, str]]) -> None:
        self.rows = rows

    def execute(self, _statement: object) -> _Rows:
        return self

    def all(self) -> list[tuple[int, str]]:
        return self.rows


@pytest.mark.parametrize(
    ("added", "single"),
    [
        ([(1, "upload")], True),
        ([(1, "upload"), (2, "upload")], False),
        ([(1, "library")], False),
        ([(2, "upload")], False),
        ([], False),
    ],
)
def test_a_single_upload_is_the_only_document_added_lately(
    added: list[tuple[int, str]], single: bool
) -> None:
    session = cast("Session", _Rows(added))

    assert blobs.single_upload(session, 1, timedelta(minutes=10)) is single


@pytest.mark.parametrize(("engine", "gated"), [("tesseract", False), ("openprocessor", True)])
def test_the_worker_takes_the_engine_and_its_gate_from_the_settings(
    tmp_path: Path, engine: str, gated: bool
) -> None:
    settings = _settings(tmp_path, ocr_engine=engine, ocr_max_wait_h=2)

    context = build_context(settings, Queue())

    assert context.ocr is backends.ocr_backend(settings)
    assert context.ocr_fallback is ocr_plugin.run_ocr
    assert (context.ocr_gate is not None) is gated
    if context.ocr_gate:
        assert context.ocr_gate.max_wait == timedelta(hours=2)
