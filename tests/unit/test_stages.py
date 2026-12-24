"""The runner and the stages against records, programs and services that live in memory."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from array import array
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

import pytest
from api_harness import FakeRedis
from catalogue_fakes import MemoryCatalogue
from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from ocrmypdf.exceptions import ExitCode
from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession

from openpapers import ocr_plugin
from openpapers.clients.engine_models import (
    AnalyzeOutput,
    Kind,
    MailOutput,
    SheetOutput,
    StoreOutput,
)
from openpapers.clients.errors import Busy, Permanent, Transient
from openpapers.clients.process import Finished
from openpapers.pipeline import codec, embedder, runner, slots
from openpapers.pipeline.context import Context
from openpapers.pipeline.flow import advance
from openpapers.pipeline.paths import StorePaths
from openpapers.pipeline.planner import MAX_ATTEMPTS
from openpapers.pipeline.rows import (
    AttachmentBlob,
    BlobFacts,
    ChunkRow,
    Outcome,
    PageRow,
    PendingChunk,
    Purged,
)
from openpapers.pipeline.stages.fallback import MAX_CHARS
from openpapers.services.mail import body_html, load_mail, mail_file
from openpapers.services.search import QUERY_PREFIX, QueryVectors
from openpapers.services.status import pipeline_status
from openpapers.settings import Settings

SHA = bytes(range(32))


class Words(BaseTokenizer):
    """One token per word."""

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def get_max_tokens(self) -> int:
        return 450

    def get_tokenizer(self) -> Any:
        return self.count_tokens


class Vectors:
    model_name = "test-model"
    revision = "r"
    dim = 2

    def __init__(self) -> None:
        self.texts: list[str] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.texts += texts
        return [[1.0, 0.0] for _ in texts]


class MemoryRecords:
    """:class:`~openpapers.pipeline.records.Records` in dictionaries."""

    def __init__(self, *blobs: BlobFacts) -> None:
        self.blobs = {blob.id: blob for blob in blobs}
        self.states: dict[tuple[int, str], str] = {}
        self.errors: dict[tuple[int, str], str | None] = {}
        self.attempts: dict[tuple[int, str], int] = {}
        self.page_rows: dict[int, list[PageRow]] = {}
        self.chunk_rows: dict[int, list[ChunkRow]] = {}
        self.vectors: dict[int, Sequence[float]] = {}
        self.attachments: list[tuple[int, AttachmentBlob]] = []
        self.touched: list[int] = []
        self.writes: list[str] = []
        self.depth = 0

    def blob(self, blob_id: int) -> BlobFacts | None:
        return self.blobs.get(blob_id)

    def blob_by_sha256(self, sha256: bytes) -> BlobFacts | None:
        return next((b for b in self.blobs.values() if b.sha256 == sha256), None)

    def set_content(self, blob_id: int, *, mime: str, kind: str, size: int) -> None:
        self.writes.append("content")
        self.blobs[blob_id] = replace(self.blobs[blob_id], mime=mime, kind=kind)

    def set_state(self, blob_id: int, state: str) -> bool:
        changed = self.blobs[blob_id].state != state
        if changed:
            self.writes.append(f"state {state}")
            self.blobs[blob_id] = replace(self.blobs[blob_id], state=state)
        return changed

    def runs(self, blob_id: int) -> dict[str, str]:
        return {stage: state for (b, stage), state in self.states.items() if b == blob_id}

    def claim(self, blob_id: int, stage: str, stale_after: timedelta) -> bool:
        if self.states.get((blob_id, stage)) in ("done", "skipped", "running"):
            return False
        self.writes.append(f"claim {stage}")
        self.states[blob_id, stage] = "running"
        self.attempts[blob_id, stage] = self.attempts.get((blob_id, stage), 0) + 1
        return True

    def finish(self, blob_id: int, stage: str, outcome: Outcome) -> None:
        self.writes.append(f"finish {stage} {outcome.state}")
        self.states[blob_id, stage] = outcome.state
        self.errors[blob_id, stage] = outcome.error_code
        if outcome.attempts is not None:
            self.attempts[blob_id, stage] = outcome.attempts

    def postpone(self, blob_id: int, stage: str) -> None:
        self.writes.append(f"postpone {stage}")
        self.states[blob_id, stage] = "queued"
        self.attempts[blob_id, stage] -= 1

    def skip(self, blob_id: int, stages: Sequence[str]) -> None:
        self.writes.append("skip")
        for stage in stages:
            self.states.setdefault((blob_id, stage), "skipped")

    def reset(self, blob_id: int, stages: Sequence[str]) -> None:
        for stage in stages:
            self.states.pop((blob_id, stage), None)

    def revive(self, blob_id: int, max_attempts: int, limits: Mapping[str, timedelta]) -> None:
        for (b, stage), state in list(self.states.items()):
            if b == blob_id and state == "failed" and self.attempts[b, stage] < max_attempts:
                self.states[b, stage] = "queued"

    def pending_blobs(self, max_attempts: int, limit: int) -> list[int]:
        return [b.id for b in self.blobs.values() if b.state in ("new", "failed")]

    def stale_blobs(self, limits: Mapping[str, timedelta], limit: int) -> list[int]:
        return []

    def pages(self, blob_id: int) -> list[PageRow]:
        return self.page_rows.get(blob_id, [])

    def replace_pages(self, blob_id: int, rows: Sequence[PageRow]) -> None:
        self.writes.append("pages")
        self.page_rows[blob_id] = list(rows)
        self.blobs[blob_id] = replace(self.blobs[blob_id], page_count=len(rows))

    def replace_chunks(self, blob_id: int, recipe: int, rows: Sequence[ChunkRow]) -> None:
        self.writes.append("chunks")
        self.chunk_rows[blob_id] = list(rows)

    def pending_chunks(self, blob_id: int, limit: int) -> list[PendingChunk]:
        return [
            PendingChunk(row.ordinal + 1, row.heading, row.text)
            for row in self.chunk_rows.get(blob_id, [])
            if row.ordinal + 1 not in self.vectors
        ][:limit]

    def save_vectors(
        self,
        *,
        model: str,
        revision: str,
        dim: int,
        vectors: Sequence[tuple[int, Sequence[float]]],
    ) -> None:
        self.writes.append("vectors")
        self.vectors |= dict(vectors)

    def attachment_depth(self, blob_id: int, limit: int) -> int:
        return self.depth

    def link_attachment(self, parent_blob_id: int, found: AttachmentBlob) -> int:
        self.attachments.append((parent_blob_id, found))
        blob_id = 100 + len(self.blobs)
        self.blobs[blob_id] = BlobFacts(blob_id, found.sha256, found.kind, found.mime, 1, "new")
        return blob_id

    def touch_documents(self, blob_id: int) -> None:
        self.touched.append(blob_id)

    def expire_links(self) -> int:
        return 0

    def prune_audit(self, before: datetime, limit: int) -> int:
        return 0

    def purge_originals(self) -> bool:
        return False

    def purge_trash(
        self, before: datetime, limit: int, remove_content: Callable[[bytes], None]
    ) -> Purged:
        return Purged(0, [])

    def remove_originals(
        self, contents: Sequence[bytes], remove_original: Callable[[bytes], None]
    ) -> None:
        raise NotImplementedError


def _mail(
    attachments: Sequence[Mapping[str, str]] = (),
    *,
    sender: str | None = None,
    subject: str | None = None,
    body_html_path: str | None = None,
) -> MailOutput:
    headers: dict[str, object] = {"from": sender, "subject": subject, "date": None}
    return MailOutput.model_validate(
        {
            "headers": headers | {"to": [], "cc": [], "message_id": None},
            "body_html_path": body_html_path,
            "attachments": list(attachments),
        }
    )


class FakeEngine:
    """Answers ``analyze``, ``store`` and ``mail`` from what a test sets."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.pages = [{"n": 1, "w_pt": 600.0, "h_pt": 800.0, "has_text": True}]
        self.sha256 = SHA.hex()
        self.kind = "pdf"
        self.mail_result = _mail()
        self.refuses = False
        self.no_grid = False

    def store(self, path: Path) -> StoreOutput:
        self.calls.append("store")
        if self.refuses:
            raise Permanent("encrypted")
        return StoreOutput(
            sha256=self.sha256, size=10, mime="application/pdf", kind=Kind(self.kind), existed=False
        )

    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeOutput:
        self.calls.append("analyze view" if source_view else "analyze")
        pages = [{"chars": 0, "rotation": 0} | page for page in self.pages]
        answer = {"pages": pages, "derived": [], "phash": -1, "minhash": None}
        return AnalyzeOutput.model_validate(answer)

    def sheet(self, sha256: str, recipe: int) -> SheetOutput:
        self.calls.append("sheet")
        if self.no_grid:
            raise Permanent("unreadable")
        return SheetOutput(derived=[f"derived/{sha256}/r{recipe}/sheet.json"])

    def mail(self, sha256: str) -> MailOutput:
        self.calls.append("mail")
        return self.mail_result


class FakeGotenberg:
    """Writes a PDF where it is asked to and remembers what it was given."""

    def __init__(self) -> None:
        self.given: list[tuple[str, bytes]] = []

    def _write(self, kind: str, what: bytes, target: Path) -> None:
        self.given.append((kind, what))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"%PDF-1.7 view")

    def office_to_pdf(self, source: Path, extension: str, target: Path) -> None:
        self._write("office", extension.encode(), target)

    def html_to_pdf(self, html: bytes, target: Path) -> None:
        self._write("html", html, target)

    def markdown_to_pdf(self, markdown: bytes, target: Path) -> None:
        self._write("markdown", markdown, target)


@pytest.fixture(autouse=True)
def plain_codec(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stages do not care how the derived files are packed (python-zstandard)."""
    monkeypatch.setattr(codec, "compress", lambda data: data)
    monkeypatch.setattr(codec, "decompress", lambda data, max_bytes=0: data)


class Queue(list[tuple[str, int]]):
    def __init__(self) -> None:
        super().__init__()
        self.delays: list[int] = []

    def __call__(self, stage: str, blob_id: int, *, delay_s: int = 0) -> None:
        self.append((stage, blob_id))
        self.delays.append(delay_s)


def _context(
    tmp_path: Path, records: MemoryRecords, engine: FakeEngine, queued: Queue | None = None
) -> Context:
    return Context(
        records=records,
        catalogue=MemoryCatalogue(),
        paths=StorePaths(tmp_path),
        engine=engine,
        gotenberg=FakeGotenberg(),
        docling=None,
        max_pages=10,
        tokenizer=Words,
        embedder=Vectors,
        enqueue=queued if queued is not None else Queue(),
    )


def _blob(kind: str = "pdf", state: str = "processing") -> BlobFacts:
    return BlobFacts(1, SHA, kind, "application/pdf", 1, state, 1)


def _geometry(paths: StorePaths) -> None:
    target = paths.geometry(SHA.hex(), 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [{"t": "The boiler was serviced.", "b": [0.1, 0.1, 0.5, 0.12]}]
    target.write_bytes(
        json.dumps({"pages": [{"n": 1, "w_pt": 600, "h_pt": 800, "lines": lines}]}).encode()
    )


def test_a_stage_that_is_done_does_nothing_when_it_runs_again(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())
    engine = FakeEngine()
    context = _context(tmp_path, records, engine)
    records.states[1, "store"] = "done"
    runner.run_stage(context, 1, "analyze")
    calls, writes = list(engine.calls), list(records.writes)

    runner.run_stage(context, 1, "analyze")

    assert engine.calls == calls == ["analyze"]
    assert records.writes == writes


def test_a_stage_another_worker_holds_is_left_alone(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())
    records.states[1, "analyze"] = "running"
    engine = FakeEngine()

    runner.run_stage(_context(tmp_path, records, engine), 1, "analyze")

    assert engine.calls == []


def test_a_blob_goes_from_pages_to_ready_and_its_documents_are_touched_once(
    tmp_path: Path,
) -> None:
    records = MemoryRecords(_blob())
    records.states[1, "store"] = "done"
    queued = Queue()
    context = _context(tmp_path, records, FakeEngine(), queued)
    _geometry(context.paths)
    for stage in ("analyze", "chunk", "classify", "embed"):
        runner.run_stage(context, 1, stage)
    runner.run_stage(context, 1, "embed")

    assert queued[:3] == [("chunk", 1), ("classify", 1), ("embed", 1)]
    assert records.page_rows[1][0] == PageRow(1, 600.0, 800.0, 0, "pdf", "not_needed", -1)
    assert [row.text for row in records.chunk_rows[1]] == ["The boiler was serviced."]
    assert list(records.vectors) == [1]
    assert (records.blobs[1].state, records.touched) == ("ready", [1])


def test_a_permanent_failure_uses_up_the_attempts_and_fails_the_blob(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())
    engine = FakeEngine()
    engine.pages = [{"n": i, "w_pt": 1.0, "h_pt": 1.0, "has_text": True} for i in range(1, 12)]

    runner.run_stage(_context(tmp_path, records, engine), 1, "analyze")

    assert records.errors[1, "analyze"] == "too_many_pages"
    assert records.attempts[1, "analyze"] == MAX_ATTEMPTS
    assert records.blobs[1].state == "failed"


class Unreachable(FakeEngine):
    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeOutput:
        raise Transient("engine_internal")


def test_a_transient_failure_waits_for_the_retry_and_then_fails(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())
    context = _context(tmp_path, records, Unreachable())

    with pytest.raises(Transient):
        runner.run_stage(context, 1, "analyze")
    assert (records.states[1, "analyze"], records.blobs[1].state) == ("queued", "processing")

    runner.run_stage(context, 1, "analyze", final_attempt=True)
    assert (records.states[1, "analyze"], records.blobs[1].state) == ("failed", "failed")


class Broken(FakeEngine):
    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeOutput:
        raise KeyError("a bug")


def test_an_unexpected_error_is_recorded_and_still_raised(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())

    with pytest.raises(KeyError):
        runner.run_stage(_context(tmp_path, records, Broken()), 1, "analyze")

    assert records.errors[1, "analyze"] == "internal"
    assert records.blobs[1].state == "failed"


def _upload(tmp_path: Path, name: str = "abc.part") -> Path:
    path = tmp_path / "staging" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"%PDF-1.7")
    return path


def test_an_upload_is_stored_and_its_staging_file_goes(tmp_path: Path) -> None:
    records = MemoryRecords(_blob(kind="other", state="new"))
    queued = Queue()
    context = _context(tmp_path, records, FakeEngine(), queued)
    upload = _upload(tmp_path)

    runner.store_upload(context, SHA.hex(), "abc.part")

    assert not upload.exists()
    assert records.states[1, "store"] == "done"
    assert records.blobs[1].kind == "pdf"
    assert queued == [("analyze", 1)]

    # The same bytes again: the second upload is consumed, the blob is not processed again.
    second = _upload(tmp_path, "def.part")
    records.states[1, "analyze"] = "running"
    runner.store_upload(context, SHA.hex(), "def.part")
    assert not second.exists()
    assert queued == [("analyze", 1)]


def test_an_upload_whose_bytes_are_not_the_blobs_is_refused(tmp_path: Path) -> None:
    records = MemoryRecords(_blob(state="new"))
    engine = FakeEngine()
    engine.sha256 = "00" * 32
    upload = _upload(tmp_path)

    runner.store_upload(_context(tmp_path, records, engine), SHA.hex(), "abc.part")

    assert records.errors[1, "store"] == "hash_mismatch"
    assert records.blobs[1].state == "failed"
    # Only success removes it: the sweep sets a refused upload aside.
    assert upload.exists()


class DroppedDatabase(MemoryRecords):
    def set_content(self, blob_id: int, *, mime: str, kind: str, size: int) -> None:
        raise Transient("database")


def test_an_upload_is_kept_until_the_blob_row_knows_what_it_is(tmp_path: Path) -> None:
    records = DroppedDatabase(_blob(kind="other", state="new"))
    upload = _upload(tmp_path)

    with pytest.raises(Transient):
        runner.store_upload(_context(tmp_path, records, FakeEngine()), SHA.hex(), "abc.part")

    assert upload.exists()


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.mark.parametrize(
    ("mime", "refused", "calls"),
    [
        (XLSX, False, ["analyze", "sheet"]),
        ("application/vnd.oasis.opendocument.spreadsheet", False, ["analyze", "sheet"]),
        # A workbook calamine cannot read still has its view PDF.
        ("application/vnd.ms-excel", True, ["analyze", "sheet"]),
        ("application/msword", False, ["analyze"]),
    ],
)
def test_analyze_makes_the_grid_of_a_spreadsheet(
    tmp_path: Path, mime: str, refused: bool, calls: list[str]
) -> None:
    records = MemoryRecords(replace(_blob(kind="office"), mime=mime))
    engine = FakeEngine()
    engine.pages = []
    engine.no_grid = refused

    runner.run_stage(_context(tmp_path, records, engine), 1, "analyze")

    assert engine.calls == calls
    assert records.states[1, "analyze"] == "done"


class SlowGrid(FakeEngine):
    def sheet(self, sha256: str, recipe: int) -> SheetOutput:
        raise Transient("engine_internal")


def test_a_grid_that_failed_for_now_is_tried_again(tmp_path: Path) -> None:
    records = MemoryRecords(replace(_blob(kind="office"), mime=XLSX))
    engine = SlowGrid()
    engine.pages = []

    with pytest.raises(Transient):
        runner.run_stage(_context(tmp_path, records, engine), 1, "analyze")

    assert records.states[1, "analyze"] != "done"


def test_a_staging_name_is_never_a_path(tmp_path: Path) -> None:
    with pytest.raises(Permanent, match="bad_staging_name"):
        StorePaths(tmp_path).staging("../../etc/passwd")


def test_an_email_attachment_becomes_a_child_blob_that_is_analysed(tmp_path: Path) -> None:
    records = MemoryRecords(_blob(kind="email"))
    engine = FakeEngine()
    engine.pages = []
    engine.mail_result = _mail(
        [{"sha256": "11" * 32, "filename": "a.pdf", "mime": "application/pdf"}], subject="Invoice"
    )
    engine.sha256 = "11" * 32
    queued = Queue()
    context = _context(tmp_path, records, engine, queued)

    runner.run_stage(context, 1, "analyze")

    [(parent, found)] = records.attachments
    assert (parent, found.filename, found.kind) == (1, "a.pdf", "pdf")
    child = next(b for b in records.blobs.values() if b.id != 1)
    assert records.states[child.id, "store"] == "done"
    assert ("analyze", child.id) in queued


@pytest.mark.parametrize(
    ("mime", "refused", "kind"),
    [("application/pdf", True, "other"), ("message/rfc822", False, "email")],
)
def test_an_attachment_the_engine_cannot_type_does_not_fail_the_email(
    tmp_path: Path, mime: str, refused: bool, kind: str
) -> None:
    records = MemoryRecords(_blob(kind="email"))
    engine = FakeEngine()
    engine.pages = []
    # The engine's mail command keeps every part; its store command refuses some.
    engine.refuses = refused
    # A message with few header lines looks like text to the sniffer.
    engine.kind = "text"
    engine.mail_result = _mail([{"sha256": "11" * 32, "filename": "a", "mime": mime}])
    context = _context(tmp_path, records, engine)
    part = context.paths.blob("11" * 32)
    part.parent.mkdir(parents=True)
    part.write_bytes(b"part")

    runner.run_stage(context, 1, "analyze")

    [(_, found)] = records.attachments
    assert (found.kind, found.mime, found.size_bytes) == (kind, mime, 4 if refused else 10)
    assert records.states[1, "analyze"] == "done"


def test_resume_queues_only_blobs_whose_bytes_are_in_the_store(tmp_path: Path) -> None:
    stored = BlobFacts(1, SHA, "pdf", "application/pdf", 1, "new")
    missing = BlobFacts(2, bytes(32), "pdf", "application/pdf", 1, "new")
    records = MemoryRecords(stored, missing)
    queued = Queue()
    context = _context(tmp_path, records, FakeEngine(), queued)
    path = context.paths.blob(SHA.hex())
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")

    runner.resume(context)

    assert queued == [("analyze", 1)]


def test_an_upload_that_was_taken_back_only_loses_its_staging_file(tmp_path: Path) -> None:
    records = MemoryRecords()
    upload = _upload(tmp_path)

    runner.store_upload(_context(tmp_path, records, FakeEngine()), SHA.hex(), "abc.part")

    assert not upload.exists()
    assert records.writes == []


def test_sending_a_failed_file_again_tries_the_failed_stage(tmp_path: Path) -> None:
    records = MemoryRecords(_blob(state="failed"))
    records.states = {(1, "store"): "done", (1, "analyze"): "failed"}
    queued = Queue()
    context = _context(tmp_path, records, FakeEngine(), queued)
    _upload(tmp_path)

    runner.store_upload(context, SHA.hex(), "abc.part")

    assert queued == [("analyze", 1)]
    assert records.blobs[1].state == "processing"


@pytest.mark.parametrize(
    ("failed", "kept", "queued_stage"),
    [
        (None, {"store"}, "analyze"),
        ("chunk", {"store", "analyze", "convert", "ocr", "layout"}, "chunk"),
    ],
)
def test_reprocess_starts_at_the_failed_stage_or_at_the_beginning(
    tmp_path: Path, failed: str | None, kept: set[str], queued_stage: str
) -> None:
    records = MemoryRecords(_blob(state="ready"))
    stages = ("store", "analyze", "convert", "ocr", "layout", "chunk", "embed")
    records.states = {(1, stage): "done" for stage in stages}
    if failed:
        records.states[1, failed] = "failed"
    queued = Queue()
    context = _context(tmp_path, records, FakeEngine(), queued)
    path = context.paths.blob(SHA.hex())
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")

    runner.reprocess(context, SHA.hex())

    # A PDF has nothing to convert: that stage is recorded as skipped on the way.
    assert {stage for stage, state in records.runs(1).items() if state == "done"} == kept
    assert queued == [(queued_stage, 1)]
    assert records.blobs[1].state == "processing"


def _stored(context: Context, data: bytes) -> None:
    path = context.paths.blob(SHA.hex())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


@pytest.mark.parametrize(
    ("source", "route", "given"),
    [
        (("office", "application/msword", b"doc"), "office", b".doc"),
        (("text", "text/markdown", b"# T"), "markdown", b"# T"),
        (("text", "text/plain", b"a <b>"), "html", b"a &lt;b&gt;"),
    ],
)
def test_what_is_not_a_pdf_is_converted_and_analysed_as_its_view(
    tmp_path: Path, source: tuple[str, str, bytes], route: str, given: bytes
) -> None:
    kind, mime, data = source
    records = MemoryRecords(BlobFacts(1, SHA, kind, mime, 1, "processing", 0))
    engine = FakeEngine()
    context = _context(tmp_path, records, engine)
    _stored(context, data)

    runner.run_stage(context, 1, "convert")

    gotenberg = context.gotenberg
    assert isinstance(gotenberg, FakeGotenberg)
    [(used, what)] = gotenberg.given
    assert used == route
    assert given in what
    assert context.paths.view(SHA.hex(), 1).exists()
    assert engine.calls == ["analyze view"]


def test_a_scan_gets_a_text_layer_that_becomes_its_view(tmp_path: Path) -> None:
    records = MemoryRecords(BlobFacts(1, SHA, "image", "image/jpeg", 1, "processing", 1))
    records.page_rows[1] = [PageRow(1, 600.0, 800.0, 0, "none", "pending")]
    engine = FakeEngine()
    seen: list[tuple[str, bool, int]] = []

    def ocr(source: Path, target: Path, *, image: bool, pages: int) -> None:
        seen.append((source.name, image, pages))
        target.write_bytes(b"%PDF-1.7 searchable")

    context = _context(tmp_path, records, engine)
    context.ocr = ocr
    _stored(context, b"jpeg")

    runner.run_stage(context, 1, "ocr")

    assert seen == [(SHA.hex(), True, 1)]
    assert context.paths.view(SHA.hex(), 1).read_bytes() == b"%PDF-1.7 searchable"
    assert [(p.text_source, p.ocr_state) for p in records.page_rows[1]] == [("ocr", "done")]


def test_ocr_reads_the_engines_jpeg_copy_of_a_heic_picture(tmp_path: Path) -> None:
    records = MemoryRecords(BlobFacts(1, SHA, "image", "image/heic", 1, "processing", 1))
    records.page_rows[1] = [PageRow(1, 600.0, 800.0, 0, "none", "pending")]
    seen: list[str] = []

    def ocr(source: Path, target: Path, *, image: bool, pages: int) -> None:
        seen.append(source.name)
        target.write_bytes(b"%PDF-1.7 searchable")

    context = _context(tmp_path, records, FakeEngine())
    context.ocr = ocr
    _stored(context, b"heic")
    copy = context.paths.derived(SHA.hex(), 1) / "image.jpg"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(b"jpeg")

    runner.run_stage(context, 1, "ocr")

    assert seen == ["image.jpg"]


class Docling:
    def convert(self, pdf: Path) -> dict[str, Any]:
        document = json.loads(
            (Path(__file__).parents[1] / "fixtures/services/docling/result.json").read_text()
        )["document"]["json_content"]
        return dict(document)


def test_doclings_reading_is_kept_and_chunked(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())
    context = _context(tmp_path, records, FakeEngine())
    context.docling = Docling()
    _stored(context, b"%PDF-1.7")

    runner.run_stage(context, 1, "layout")
    runner.run_stage(context, 1, "chunk")

    assert context.paths.docling(SHA.hex(), 1).exists()
    [chunk] = records.chunk_rows[1]
    assert [element["box"] for element in chunk.elements] == [
        [0.1, 0.1, 0.5, 0.15],
        [0.1, 0.25, 0.5, 0.3],
    ]


def test_an_email_has_a_header_chunk_first(tmp_path: Path) -> None:
    records = MemoryRecords(_blob(kind="email"))
    context = _context(tmp_path, records, FakeEngine())
    _geometry(context.paths)
    headers = {
        "from": "a sender",
        "to": ["one", "two"],
        "cc": [],
        "subject": "Invoice",
        "date": None,
    }
    saved = {"headers": headers, "attachments": []}
    target = mail_file(tmp_path, SHA, 1)
    target.write_text(json.dumps(saved))

    runner.run_stage(context, 1, "chunk")

    header, body = records.chunk_rows[1]
    assert header.kind == "email_header"
    assert header.text == "From: a sender\nTo: one, two\nSubject: Invoice"
    assert (header.ordinal, body.ordinal) == (0, 1)


def test_a_body_path_outside_the_store_is_refused(tmp_path: Path) -> None:
    with pytest.raises(Permanent, match="outside_store"):
        StorePaths(tmp_path / "store").inside("../secret.html")


@pytest.mark.parametrize(
    ("returncode", "timed_out", "error", "code"),
    [
        (ExitCode.encrypted_pdf, False, Permanent, "encrypted"),
        (ExitCode.input_file, False, Permanent, "ocr_unreadable"),
        (ExitCode.missing_dependency, False, Permanent, "ocr_setup"),
        (ExitCode.child_process_error, False, Permanent, "ocr_failed"),
        (-9, False, Transient, "ocr_killed"),
        (-9, True, Permanent, "ocr_timeout"),
    ],
)
def test_each_way_ocrmypdf_ends_is_a_typed_error(
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    timed_out: bool,
    error: type[Exception],
    code: str,
) -> None:
    finished = Finished(returncode=returncode, stdout=b"", timed_out=timed_out)
    monkeypatch.setattr(ocr_plugin, "run_bounded", lambda *_, **__: finished)

    with pytest.raises(error, match=f"^{code}$"):
        ocr_plugin.run_ocr(Path("in"), Path("out"), image=False, pages=1)


def test_a_scan_keeps_pages_with_text_and_an_image_says_its_resolution() -> None:
    scan = ocr_plugin.arguments(Path("in.pdf"), Path("out.pdf"), image=False)
    photo = ocr_plugin.arguments(Path("in.jpg"), Path("out.pdf"), image=True)

    assert scan[scan.index("--mode") + 1] == "skip"
    assert "--image-dpi" not in scan
    assert photo[photo.index("--image-dpi") + 1] == "300"
    assert photo[-2:] == ["in.jpg", "out.pdf"]


class Rows:
    """An ``AsyncSession`` whose two status statements answer with these rows."""

    def __init__(self, *answers: list[tuple[Any, ...]]) -> None:
        self.answers = list(answers)

    def execute(self, statement: object) -> list[tuple[Any, ...]]:
        return self.answers.pop(0)

    async def run_sync(self, work: Callable[[Any], Any]) -> Any:
        return work(self)


async def test_the_status_counts_open_and_failed_runs_and_those_waiting_for_a_gpu() -> None:
    session = Rows(
        [("ocr", "waiting_gpu", 3), ("layout", "queued", 2), ("ocr", "failed", 1)],
        [("ocr", "encrypted", 1)],
    )

    status = await pipeline_status(cast("AsyncSession", session))

    assert status.waiting_gpu == 3
    assert [(c.stage, c.state, c.count) for c in status.counts][1] == ("layout", "queued", 2)
    assert [(f.stage, f.error_code, f.count) for f in status.failures] == [("ocr", "encrypted", 1)]


@contextmanager
def _taken() -> Iterator[None]:
    raise Busy("layout_busy")
    yield


def test_layout_waits_for_the_one_slot_without_spending_an_attempt(tmp_path: Path) -> None:
    records = MemoryRecords(_blob())
    queued = Queue()
    context = _context(tmp_path, records, FakeEngine(), queued)
    context.docling = Docling()
    context.layout_slot = _taken
    _stored(context, b"%PDF-1.7")

    runner.run_stage(context, 1, "layout")

    assert (records.states[1, "layout"], records.attempts[1, "layout"]) == ("queued", 0)
    assert (queued, queued.delays) == ([("layout", 1)], [runner.BUSY_DELAY_S])
    assert not context.paths.docling(SHA.hex(), 1).exists()


class Lock:
    """A Redis lock that is free or held, or a broker that is away."""

    def __init__(self, *, free: bool = True, away: bool = False) -> None:
        self.free, self.away = free, away
        self.released = 0
        self.asked: list[tuple[str, int]] = []

    def lock(self, name: str, *, timeout: int) -> Lock:
        self.asked.append((name, timeout))
        return self

    def acquire(self, *, blocking: bool) -> bool:
        if self.away:
            raise RedisConnectionError("away")
        return self.free

    def release(self) -> None:
        self.released += 1


def test_the_slot_is_given_back_even_when_the_work_fails() -> None:
    broker = Lock()

    def work() -> None:
        with slots.single_slot(cast("Redis", broker), "openpapers:layout", hold_s=60):
            raise KeyError("a bug")

    with pytest.raises(KeyError):
        work()

    assert (broker.asked, broker.released) == ([("openpapers:layout", 60)], 1)


@pytest.mark.parametrize(
    ("broker", "error"), [(Lock(free=False), Busy), (Lock(away=True), Transient)]
)
def test_a_held_slot_or_a_missing_broker_stops_the_work(
    broker: Lock, error: type[Exception]
) -> None:
    ran = []

    def work() -> None:
        with slots.single_slot(cast("Redis", broker), "openpapers:layout", hold_s=60):
            ran.append(True)

    with pytest.raises(error):
        work()

    assert (ran, broker.released) == ([], 0)


def _waiting(tmp_path: Path, data: bytes, *, hours: float = 2) -> Path:
    path = _upload(tmp_path, f"{hashlib.sha256(data).hexdigest()[:8]}.part")
    path.write_bytes(data)
    then = time.time() - hours * 3600
    os.utime(path, (then, then))
    return path


def _new_blob(data: bytes, state: str = "new") -> BlobFacts:
    return BlobFacts(1, hashlib.sha256(data).digest(), "other", "application/pdf", 1, state)


def test_an_upload_whose_store_task_was_lost_is_stored_by_the_resume_pass(tmp_path: Path) -> None:
    records = MemoryRecords(_new_blob(b"lost"))
    engine = FakeEngine()
    engine.sha256 = records.blobs[1].hex
    queued = Queue()
    context = _context(tmp_path, records, engine, queued)
    upload = _waiting(tmp_path, b"lost")

    runner.resume(context)

    assert not upload.exists()
    assert records.states[1, "store"] == "done"
    assert ("analyze", 1) in queued


@pytest.mark.parametrize(
    ("row", "hours", "left"),
    [
        ((None, None, False), 2, []),
        (("ready", "done", True), 2, []),
        (("failed", "failed", False), 2, [".failed"]),
        (("new", "running", False), 2, [".part"]),
        (("new", None, False), 0, [".part"]),
    ],
    ids=["orphan", "redundant", "refused", "being-stored", "still-arriving"],
)
def test_what_the_resume_pass_does_with_other_files_in_staging(
    tmp_path: Path, row: tuple[str | None, str | None, bool], hours: float, left: list[str]
) -> None:
    # The blob's state, its store run, and whether its bytes are placed already.
    state, run, placed = row
    records = MemoryRecords(*([_new_blob(b"data", state)] if state else []))
    if run:
        records.states[1, "store"] = run
    engine = FakeEngine()
    context = _context(tmp_path, records, engine)
    if placed:
        path = context.paths.blob(hashlib.sha256(b"data").hexdigest())
        path.parent.mkdir(parents=True)
        path.write_bytes(b"data")
    _waiting(tmp_path, b"data", hours=hours)

    runner.sweep_staging(context)

    assert [p.suffix for p in (tmp_path / "staging").iterdir()] == left
    for failed in (tmp_path / "staging").glob("*.failed"):
        assert time.time() - failed.stat().st_mtime < 60
    assert "store" not in engine.calls


def test_search_embeds_a_query_with_the_pipelines_embedder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Model:
        embedding_size = 384

        def __init__(self, **options: object) -> None:
            self.options = options

        def embed(self, texts: list[str], **options: object) -> Iterator[Any]:
            return (array("d", [float(len(t)), 2.0]) for t in texts)

    settings = Settings(store_dir=tmp_path, models_dir=tmp_path)
    (tmp_path / "bge-small-en-v1.5" / embedder.PINNED_REVISION).mkdir(parents=True)
    monkeypatch.setattr(embedder, "TextEmbedding", Model)
    monkeypatch.setenv("RAYON_NUM_THREADS", "1")
    vectors = QueryVectors(FakeRedis(), embedder.FastEmbedder(settings))

    assert vectors.model == settings.embed_model
    assert asyncio.run(vectors.vector("boiler")) == [float(len(QUERY_PREFIX) + 6), 2.0]


def test_the_api_reads_what_the_pipeline_kept_of_an_email(tmp_path: Path) -> None:
    records = MemoryRecords(_blob(kind="email"))
    engine = FakeEngine()
    engine.pages = []
    body = f"derived/{SHA.hex()}/mail/body.html"
    engine.mail_result = _mail(sender="a sender", subject="Invoice", body_html_path=body)
    context = _context(tmp_path, records, engine)
    (tmp_path / body).parent.mkdir(parents=True)
    (tmp_path / body).write_text("<p>Hello</p>")

    runner.run_stage(context, 1, "analyze")

    stored = load_mail(tmp_path, SHA, 1)
    assert stored is not None
    assert (stored.headers["from"], stored.headers["subject"]) == ("a sender", "Invoice")
    assert stored.attachments == []
    assert body_html(tmp_path, stored) == "<p>Hello</p>"
    assert load_mail(tmp_path, bytes(32), 1) is None


class FakeTika:
    """Gives the text a test sets."""

    def __init__(self, text: str) -> None:
        self.answer = text
        self.read: list[Path] = []

    def text(self, source: Path) -> str:
        self.read.append(source)
        return self.answer


def _other(tmp_path: Path, text: str) -> tuple[Context, MemoryRecords, FakeTika, FakeEngine]:
    records = MemoryRecords(replace(_blob(kind="other"), page_count=None))
    records.states[1, "store"] = "done"
    engine, tika, queued = FakeEngine(), FakeTika(text), Queue()
    context = replace(_context(tmp_path, records, engine, queued), tika=tika)
    advance(context, 1)
    while queued:
        stage, blob_id = queued.pop(0)
        runner.run_stage(context, blob_id, stage)
    return context, records, tika, engine


def test_an_unknown_format_becomes_one_chunk_of_tikas_text_with_no_anchor(tmp_path: Path) -> None:
    context, records, tika, engine = _other(tmp_path, "A recipe for marmalade.\n\nBoil it.")

    [chunk] = records.chunk_rows[1]
    assert (chunk.kind, chunk.text) == ("text", "A recipe for marmalade.\n\nBoil it.")
    assert (chunk.page_from, chunk.page_to, list(chunk.elements)) == (0, 0, [])
    assert tika.read == [context.paths.blob(SHA.hex())]
    assert engine.calls == []
    assert (records.blobs[1].state, list(records.vectors)) == ("ready", [1])


def test_the_fallback_text_is_cut_to_what_the_search_column_holds(tmp_path: Path) -> None:
    _, records, _, _ = _other(tmp_path, "word " * MAX_CHARS)

    assert len(records.chunk_rows[1][0].text) <= MAX_CHARS


def test_an_unknown_format_with_no_text_is_ready_without_chunks(tmp_path: Path) -> None:
    _, records, _, _ = _other(tmp_path, "")

    assert (records.chunk_rows[1], records.blobs[1].state) == ([], "ready")
