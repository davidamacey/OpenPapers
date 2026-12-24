"""Folders: a library indexed in place, and the scanner's folder that is consumed (plan 2 D2, 8).

A library's file is never copied or changed: the blob's name in the store is a link to it, and only
what is derived from it is written to the store. A file that disappears trashes its document only
when two scans report it gone. The scanner's folder is emptied into the store, its files moving to
``done/`` (or ``failed/``).
"""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path
from typing import IO, Any

from sqlalchemy.orm import Session

from ...clients.engine_models import ScanEntry, StoreOutput
from ...clients.errors import Busy, Permanent, StepError
from ...repos import processing, sources
from ...repos.documents import NewDocument
from ...services import sources as declared
from ...services.files import blob_path
from ..ingest import (
    IngestContext,
    NewFile,
    add_document,
    place_again,
    reraise_setup_fault,
    start,
)

SCAN_HOLD_S = 7 * 3600
MANIFEST_PAGE = 5000
APPLY_BATCH = 1000
# Backfill adds work only while fewer stages than this wait or run, so uploads go first.
IDLE_OPEN_RUNS = 20
CONSUME_LIMIT = 50
# A file written to more recently than this may still be arriving.
SETTLE_S = 30
CONSUMED = ("done", "failed")

log = logging.getLogger(__name__)


def declare(ingest: IngestContext) -> None:
    """Read the configuration files into the database."""
    with ingest.sessions.begin() as session:
        declared.declare_folders(session, ingest.libraries_config)
        declared.declare_mail(session, ingest.mail_config)


def scan_all(ingest: IngestContext) -> None:
    """Queue a scan of every library that is on."""
    declare(ingest)
    with ingest.sessions.begin() as session:
        found = sources.enabled(session, "library")
    for source_id in found:
        ingest.enqueue_source(source_id)


# Libraries


def _inside(root: Path, rel_path: str) -> Path:
    parts = Path(rel_path).parts
    if not parts or Path(rel_path).is_absolute() or ".." in parts:
        raise Permanent("outside_library")
    return root / rel_path


def _seconds(when: datetime) -> int:
    # SQLite, in the tests, gives back times without their zone; all stored times are UTC.
    return int((when if when.tzinfo else when.replace(tzinfo=UTC)).timestamp())


def _write_manifest(ingest: IngestContext, source_id: int, out: IO[str]) -> None:
    after = ""
    while True:
        with ingest.sessions.begin() as session:
            rows = sources.manifest(session, source_id, after, MANIFEST_PAGE)
        for row in rows:
            sha256 = None if row.sha256 is None else row.sha256.hex()
            entry = ScanEntry(
                rel_path=row.rel_path,
                size=row.size_bytes,
                mtime=_seconds(row.mtime),
                sha256=sha256,
                change="unchanged",
            )
            out.write(entry.model_dump_json(exclude={"change"}) + "\n")
        if len(rows) < MANIFEST_PAGE:
            return
        after = rows[-1].rel_path


def _link(store: Path, sha256: bytes, target: Path) -> bool:
    """Name the blob by a link to the file, unless the store has the bytes already."""
    path = blob_path(store, sha256)
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    # A link whose file went away.
    path.unlink(missing_ok=True)
    with suppress(FileExistsError):
        path.symlink_to(target)
    return True


def _release(session: Session, store: Path, row: Any, target: Path) -> None:
    """The file no longer holds the row's content: stop naming the blob by it."""
    if row.sha256 is None:
        return
    path = blob_path(store, row.sha256)
    if not path.is_symlink() or os.readlink(path) != str(target):
        return
    path.unlink(missing_ok=True)
    other = sources.same_content(session, row.sha256, row.id)
    if other is not None:
        _link(store, row.sha256, _inside(Path(other.root), other.rel_path))


class _Diff:
    """The changes one batch of scan entries makes to ``library_file``."""

    def __init__(self, source: Any, scan_no: int) -> None:
        self.source = source
        self.scan_no = scan_no
        self.added: list[sources.FileRow] = []
        self.changed: list[dict[str, Any]] = []
        self.gone: list[Any] = []
        self.replaced: list[Any] = []

    def present(self, entry: ScanEntry, old: Any) -> None:
        include = self.source.settings.get("include")
        wanted = declared.included(entry.rel_path, include)
        sha256 = None if entry.sha256 is None else bytes.fromhex(entry.sha256)
        mtime = datetime.fromtimestamp(entry.mtime, UTC)
        if old is None:
            self.added.append(
                sources.FileRow(
                    self.source.id,
                    entry.rel_path,
                    entry.size,
                    mtime,
                    sha256,
                    wanted and sha256 is not None,
                    self.scan_no,
                )
            )
            return
        if sha256 is None:
            # It could not be read this time: the next scan tries again.
            if old.missing_scan is not None:
                self.changed.append({"id": old.id, "missing_scan": None})
            return
        other = sha256 != old.sha256
        never_tried = old.blob_id is None and old.error_code is None
        pending = wanted and (other or never_tried or old.pending)
        same_stat = entry.size == old.size_bytes and entry.mtime == _seconds(old.mtime)
        if not other and same_stat and old.missing_scan is None and pending == old.pending:
            return
        if other:
            self.replaced.append(old)
        self.changed.append(
            {
                "id": old.id,
                "size_bytes": entry.size,
                "mtime": mtime,
                "sha256": sha256,
                "pending": pending,
                "missing_scan": None,
                "error_code": None if other else old.error_code,
                "seen_scan": self.scan_no,
            }
        )

    def removed(self, old: Any) -> None:
        if old.missing_scan is None:
            self.changed.append({"id": old.id, "missing_scan": self.scan_no})
        elif old.missing_scan < self.scan_no:
            self.gone.append(old)


def _apply(ingest: IngestContext, source: Any, scan_no: int, entries: Sequence[ScanEntry]) -> None:
    store, root = ingest.pipeline.paths.root, Path(source.root)
    with ingest.sessions.begin() as session:
        known = sources.files(session, source.id, [entry.rel_path for entry in entries])
        diff = _Diff(source, scan_no)
        for entry in entries:
            old = known.get(entry.rel_path)
            if entry.change != "removed":
                diff.present(entry, old)
            elif old is not None:
                diff.removed(old)
        sources.add_files(session, diff.added)
        sources.change_files(session, diff.changed)
        for row in diff.replaced:
            _release(session, store, row, _inside(root, row.rel_path))
        for row in diff.gone:
            if row.document_id is not None and not sources.has_other_file(
                session, row.document_id, row.id
            ):
                sources.trash(session, row.document_id)
            _release(session, store, row, _inside(root, row.rel_path))
        sources.delete_files(session, [row.id for row in diff.gone])


def _scan_library(ingest: IngestContext, source: Any) -> None:
    with ingest.sessions.begin() as session:
        scan_no = sources.next_scan_no(session, source.id)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".ndjson") as manifest:
        _write_manifest(ingest, source.id, manifest)
        manifest.flush()
        entries = ingest.scanner(
            Path(source.root),
            Path(manifest.name),
            declared.extensions(source.settings.get("include")),
        )
    for batch in batched(entries, APPLY_BATCH):
        _apply(ingest, source, scan_no, batch)


# Backfill


def quota(now: datetime, per_hour: int) -> int:
    """How many files this minute may bring in; any sixty minutes add up to ``per_hour``."""
    minute = int(now.timestamp()) // 60
    return (minute + 1) * per_hour // 60 - minute * per_hour // 60


def _refuse(ingest: IngestContext, row: Any, target: Path, code: str) -> None:
    log.warning("library file %d refused: %s", row.id, code)
    with ingest.sessions.begin() as session:
        sources.change_files(session, [{"id": row.id, "pending": False, "error_code": code}])
        _release(session, ingest.pipeline.paths.root, row, target)


def _take(ingest: IngestContext, row: Any) -> bool:
    """One waiting file becomes a document or a new version. False: left for a later scan."""
    target = _inside(Path(row.root), row.rel_path)
    try:
        found = target.stat()
    except OSError:
        return False
    if found.st_size != row.size_bytes or int(found.st_mtime) != _seconds(row.mtime):
        return False
    store = ingest.pipeline.paths.root
    _link(store, row.sha256, target)
    try:
        stored = ingest.pipeline.engine.store(blob_path(store, row.sha256))
    except Permanent as error:
        reraise_setup_fault(error)
        _refuse(ingest, row, target, error.code)
        return True
    if stored.sha256 != row.sha256.hex():
        with ingest.sessions.begin() as session:
            _release(session, store, row, target)
        return False
    blob_id = _record(ingest, row, stored)
    # A purge may have deleted the copy the link deferred to (ingest.place_again).
    _link(store, row.sha256, target)
    if blob_id is not None:
        start(ingest.pipeline, blob_id)
    return True


def _record(ingest: IngestContext, row: Any, stored: StoreOutput) -> int | None:
    name = Path(row.rel_path)
    with ingest.sessions.begin() as session:
        blob_id = sources.ensure_blob(
            session, row.sha256, mime=stored.mime, kind=stored.kind, size=stored.size
        )
        document_id = row.document_id
        if document_id is not None:
            sources.add_version(session, document_id, blob_id, name.name)
        else:
            # Two files with the same bytes are two files: each gets its document.
            document_id = sources.add_document(
                session,
                NewDocument(
                    owner_id=row.owner_id,
                    source_id=row.source_id,
                    title=name.stem or name.name,
                    blob_id=blob_id,
                    visibility=row.default_visibility,
                    filename=name.name,
                ),
            )
        sources.change_files(
            session,
            [{"id": row.id, "pending": False, "blob_id": blob_id, "document_id": document_id}],
        )
    return blob_id


def backfill(ingest: IngestContext) -> int:
    """Bring in this minute's share of the waiting files, only while the pipeline is idle; how
    many were taken."""
    with ingest.sessions.begin() as session:
        busy = sum(
            count
            for _, state, count in processing.open_counts(session)
            if state in ("queued", "running")
        )
        allowed = min(quota(ingest.now(), ingest.backfill_per_hour), IDLE_OPEN_RUNS - busy)
        if allowed <= 0:
            return 0
        rows = sources.pending_files(session, allowed)
    return sum(_take(ingest, row) for row in rows)


# The scanner's folder


def _waiting(root: Path, include: list[str] | None, before: float) -> list[Path]:
    found: list[Path] = []
    for folder, names, files in os.walk(root):
        here = Path(folder)
        names[:] = sorted(
            name
            for name in names
            if not name.startswith(".") and not (here == root and name in CONSUMED)
        )
        for name in sorted(files):
            path = here / name
            rel = str(path.relative_to(root))
            if name.startswith(".") or path.is_symlink() or not declared.included(rel, include):
                continue
            with suppress(FileNotFoundError):
                if path.stat().st_mtime <= before:
                    found.append(path)
            if len(found) == CONSUME_LIMIT:
                return found
    return found


def _set_aside(root: Path, path: Path, into: str) -> None:
    target = root / into / path.relative_to(root)
    target.parent.mkdir(parents=True, exist_ok=True)
    number = 1
    while target.exists():
        number += 1
        target = target.with_name(f"{path.stem} ({number}){path.suffix}")
    shutil.move(path, target)


def _consume(ingest: IngestContext, source: Any) -> None:
    root = Path(source.root)
    before = ingest.now().timestamp() - SETTLE_S
    for path in _waiting(root, source.settings.get("include"), before):
        try:
            stored = ingest.pipeline.engine.store(path)
        except Permanent as error:
            reraise_setup_fault(error)
            log.warning("a scanned file was refused: %s", error.code)
            _set_aside(root, path, "failed")
            continue
        new = NewFile(source.owner_id, source.id, path.stem, path.name, source.default_visibility)
        with ingest.sessions.begin() as session:
            made = add_document(session, stored, new)
        place_again(ingest.pipeline, stored.sha256, path)
        if made is not None:
            start(ingest.pipeline, made[0])
        _set_aside(root, path, "done")


def consume_scanners(ingest: IngestContext) -> None:
    """Empty every scanner folder that is on."""
    with ingest.sessions.begin() as session:
        found = sources.enabled(session, "scanner")
    for source_id in found:
        scan_source(ingest, source_id)


def scan_source(ingest: IngestContext, source_id: int) -> None:
    """Scan a library or empty a scanner folder, one worker at a time, and record how it went."""
    try:
        with ingest.slot(f"openpapers:source:{source_id}", hold_s=SCAN_HOLD_S):
            with ingest.sessions.begin() as session:
                source = sources.get(session, source_id)
            if source is None or not source.enabled or source.root is None:
                return
            run = {"library": _scan_library, "scanner": _consume}.get(source.kind)
            if run is None:
                return
            try:
                run(ingest, source)
                state = "ok"
            except StepError as error:
                state = error.code
            except OSError as error:
                log.warning("source %d cannot be read: %s", source_id, type(error).__name__)
                state = "unreadable"
            with ingest.sessions.begin() as session:
                sources.scanned(session, source_id, state)
    except Busy:
        return
