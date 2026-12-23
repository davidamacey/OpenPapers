"""Folders indexed in place (plan 2 D2): what a scan reads, keeps, trashes and links."""

from __future__ import annotations

import hashlib
import os
from datetime import timedelta
from pathlib import Path

import pytest
from sources_fakes import NOW, Sources

from openpapers.clients.engine_models import StoreOutput
from openpapers.clients.errors import Permanent
from openpapers.pipeline.stages import scan
from openpapers.pipeline.stages.store import consume
from openpapers.services.files import blob_path


@pytest.fixture
def world(tmp_path: Path) -> Sources:
    return Sources(tmp_path)


def library(world: Sources, *, include: str = "", kind: str = "library") -> Path:
    root = world.tmp / kind
    root.mkdir(exist_ok=True)
    world.ingest.libraries_config.write_text(
        f"libraries:\n  - {{name: Docs, kind: {kind}, root: {root}, owner: ann{include}}}\n"
    )
    scan.declare(world.ingest)
    return root


def write(root: Path, name: str, data: bytes, *, mtime: int = 1_000_000) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (mtime, mtime))
    return path


def rescan(world: Sources) -> None:
    (source_id,) = [row[0] for row in world.rows("SELECT id FROM source WHERE kind != 'upload'")]
    scan.scan_source(world.ingest, source_id)


def documents(world: Sources) -> list[tuple[str, bool]]:
    return [
        (title, deleted is not None)
        for title, deleted in world.rows("SELECT title, deleted_at FROM document ORDER BY title")
    ]


def test_a_rescan_with_one_changed_file_hashes_one_file(world: Sources) -> None:
    root = library(world)
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        write(root, name, name.encode())
    rescan(world)
    scan.backfill(world.ingest)
    world.scanner.hashed.clear()
    write(root, "b.pdf", b"changed", mtime=2_000_000)

    rescan(world)

    assert world.scanner.hashed == ["b.pdf"]


def test_files_not_yet_ingested_are_not_hashed_again(world: Sources) -> None:
    root = library(world)
    write(root, "a.pdf", b"a")
    rescan(world)
    world.scanner.hashed.clear()

    rescan(world)

    assert world.scanner.hashed == []


def test_a_removed_file_is_trashed_only_after_two_scans_agree(world: Sources) -> None:
    root = library(world)
    write(root, "keep.pdf", b"keep")
    gone = write(root, "gone.pdf", b"gone")
    rescan(world)
    scan.backfill(world.ingest)
    gone.unlink()

    rescan(world)

    assert documents(world) == [("gone", False), ("keep", False)]

    rescan(world)

    assert documents(world) == [("gone", True), ("keep", False)]
    assert world.rows("SELECT rel_path FROM library_file") == [("keep.pdf",)]
    assert not blob_path(world.store, _sha(b"gone")).is_symlink()


def test_a_file_that_returns_before_the_second_scan_stays(world: Sources) -> None:
    root = library(world)
    write(root, "keep.pdf", b"keep")
    path = write(root, "a.pdf", b"a")
    rescan(world)
    scan.backfill(world.ingest)
    path.unlink()
    rescan(world)
    write(root, "a.pdf", b"a")
    rescan(world)
    path.unlink()

    rescan(world)

    assert documents(world) == [("a", False), ("keep", False)]


def test_only_the_listed_types_become_documents(world: Sources) -> None:
    root = library(world)
    for name in ("a.PDF", "b.docx", "c.jpeg", "code.py", "page.html", "book.epub", "noext"):
        write(root, name, name.encode())
    rescan(world)

    scan.backfill(world.ingest)

    assert documents(world) == [("a", False), ("b", False), ("c", False)]


def test_a_folder_list_can_only_narrow_the_types(world: Sources) -> None:
    root = library(world, include=", include: [pdf, py]")
    for name in ("a.pdf", "b.docx", "code.py"):
        write(root, name, name.encode())
    rescan(world)

    scan.backfill(world.ingest)

    assert documents(world) == [("a", False)]


def test_a_library_file_is_linked_not_copied_and_stays_untouched(world: Sources) -> None:
    root = library(world)
    path = write(root, "sub/a.pdf", b"original")
    rescan(world)

    scan.backfill(world.ingest)

    blob = blob_path(world.store, _sha(b"original"))
    assert blob.is_symlink()
    assert os.readlink(blob) == str(path)
    assert path.read_bytes() == b"original"
    assert [stage for stage, _ in world.queued] == ["analyze"]


def test_a_changed_file_is_a_new_version_of_its_document(world: Sources) -> None:
    root = library(world)
    write(root, "a.pdf", b"one")
    rescan(world)
    scan.backfill(world.ingest)
    write(root, "a.pdf", b"two", mtime=2_000_000)
    rescan(world)

    scan.backfill(world.ingest)

    assert world.rows("SELECT count(*) FROM document") == [(1,)]
    assert world.rows("SELECT version_no FROM document_version ORDER BY id") == [(1,), (2,)]
    assert not blob_path(world.store, _sha(b"one")).is_symlink()


def test_an_upload_of_the_same_bytes_takes_the_links_place(world: Sources) -> None:
    root = library(world)
    write(root, "a.pdf", b"same")
    rescan(world)
    scan.backfill(world.ingest)
    staging = world.store / "staging"
    staging.mkdir()
    (staging / "u.part").write_bytes(b"same")
    facts = world.ingest.pipeline.records.blob_by_sha256(_sha(b"same"))
    assert facts is not None

    consume(world.ingest.pipeline, facts, "u.part")

    assert not blob_path(world.store, _sha(b"same")).is_symlink()
    assert blob_path(world.store, _sha(b"same")).read_bytes() == b"same"


def test_the_backfill_waits_while_the_pipeline_is_busy(world: Sources) -> None:
    root = library(world)
    write(root, "a.pdf", b"a")
    rescan(world)
    with world.database.begin() as connection:
        connection.exec_driver_sql("INSERT INTO blob (sha256, size_bytes) VALUES (x'00', 1)")
        for number in range(scan.IDLE_OPEN_RUNS):
            connection.exec_driver_sql(
                "INSERT INTO processing_run (blob_id, stage, state) "
                f"VALUES (1, 'stage{number}', 'queued')"
            )

    assert scan.backfill(world.ingest) == 0


def test_a_broken_engine_refuses_no_file(world: Sources, monkeypatch: pytest.MonkeyPatch) -> None:
    root = library(world)
    write(root, "a.pdf", b"a")
    rescan(world)

    def missing(path: Path) -> StoreOutput:
        raise Permanent("engine_missing")

    monkeypatch.setattr(world.engine, "store", missing)

    with pytest.raises(Permanent):
        scan.backfill(world.ingest)

    assert world.rows("SELECT pending, error_code FROM library_file") == [(1, None)]


@pytest.mark.parametrize("per_hour", [1, 30, 600, 601])
def test_any_hour_of_ticks_adds_up_to_the_rate(per_hour: int) -> None:
    ticks = [NOW + timedelta(minutes=minute) for minute in range(60)]

    assert sum(scan.quota(now, per_hour) for now in ticks) == per_hour


def test_the_scanner_folder_is_consumed_into_done(world: Sources) -> None:
    root = library(world, kind="scanner")
    write(root, "scan.pdf", b"page")
    write(root, "notes.py", b"not a type")

    rescan(world)

    assert documents(world) == [("scan", False)]
    assert (root / "done" / "scan.pdf").read_bytes() == b"page"
    assert not (root / "scan.pdf").exists()
    assert (root / "notes.py").exists()
    assert not blob_path(world.store, _sha(b"page")).is_symlink()


def _sha(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def test_a_file_stays_readable_when_its_leftover_copy_is_deleted_while_it_is_taken(
    world: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = library(world)
    file = write(root, "a.pdf", b"seen before")
    # A copy the store kept from a document that the purge is about to remove.
    leftover = blob_path(world.store, hashlib.sha256(b"seen before").digest())
    leftover.parent.mkdir(parents=True)
    leftover.write_bytes(b"seen before")
    rescan(world)
    store = world.engine.store

    def store_then_purge(path: Path) -> StoreOutput:
        stored = store(path)
        leftover.unlink()
        return stored

    monkeypatch.setattr(world.engine, "store", store_then_purge)

    scan.backfill(world.ingest)

    assert leftover.is_symlink()
    assert leftover.read_bytes() == file.read_bytes()


def test_a_scanned_file_is_stored_again_when_a_purge_deleted_the_copy_before_its_row(
    world: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = library(world, kind="scanner")
    write(root, "a.pdf", b"seen before")
    copy = blob_path(world.store, hashlib.sha256(b"seen before").digest())
    store = world.engine.store
    calls: list[Path] = []

    def store_then_purge_once(path: Path) -> StoreOutput:
        stored = store(path)
        calls.append(path)
        if len(calls) == 1:
            copy.unlink()
        return stored

    monkeypatch.setattr(world.engine, "store", store_then_purge_once)

    scan.consume_scanners(world.ingest)

    assert copy.read_bytes() == b"seen before"
    assert (root / "done" / "a.pdf").is_file()
