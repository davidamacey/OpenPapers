"""What the folder scans and the mail poll share: their dependencies and how a file they found
enters the pipeline."""

from __future__ import annotations

from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from ..clients.engine_models import ScanEntry, StoreOutput
from ..clients.errors import Permanent
from ..clients.imap import Mailbox, MailServer
from ..repos import sources
from ..repos.documents import NewDocument
from .context import Context
from .flow import advance
from .rows import DONE


class Scanner(Protocol):
    """``clients.engine.EngineClient.scan``."""

    def __call__(self, root: Path, manifest: Path, include: Collection[str]) -> list[ScanEntry]: ...


class Slot(Protocol):
    """Hold a name for a block; :class:`~openpapers.clients.errors.Busy` when it is taken."""

    def __call__(self, name: str, *, hold_s: int) -> AbstractContextManager[None]: ...


@dataclass
class IngestContext:
    """The pipeline and what the sources need on top of it."""

    pipeline: Context
    sessions: sessionmaker[Session]
    scanner: Scanner
    mailbox: Callable[[MailServer], AbstractContextManager[Mailbox]]
    slot: Slot
    enqueue_source: Callable[[int], None]
    libraries_config: Path
    mail_config: Path
    backfill_per_hour: int
    secrets_dir: Path
    now: Callable[[], datetime] = lambda: datetime.now(UTC)


@dataclass(frozen=True)
class NewFile:
    """A stored file that is to become a document."""

    owner_id: int
    source_id: int
    title: str
    filename: str
    visibility: str
    tags: Sequence[str] = ()


# The engine is missing or does not speak the contract: no file is at fault.
_SETUP_FAULTS = frozenset({"engine_missing", "engine_usage", "engine_output"})


def reraise_setup_fault(error: Permanent) -> None:
    """A file is only refused for what is wrong with it."""
    if error.code in _SETUP_FAULTS:
        raise error


def add_document(session: Session, stored: StoreOutput, new: NewFile) -> tuple[int, int] | None:
    """``(blob id, document id)``; None when the owner already holds these bytes."""
    sha256 = bytes.fromhex(stored.sha256)
    blob_id = sources.ensure_blob(
        session, sha256, mime=stored.mime, kind=stored.kind, size=stored.size
    )
    if sources.held(session, new.owner_id, blob_id):
        return None
    document = NewDocument(
        owner_id=new.owner_id,
        source_id=new.source_id,
        title=new.title,
        blob_id=blob_id,
        visibility=new.visibility,
        filename=new.filename,
    )
    return blob_id, sources.add_document(session, document, new.tags)


def place_again(context: Context, sha256: str, source: Path) -> None:
    """For bytes that were stored before the row that names them: a purge that deletes originals
    may have removed them in between (``repos.trash.remove_originals``). The row holds them now,
    so they are stored from their source once more."""
    if not context.paths.blob(sha256).exists():
        context.engine.store(source)


def start(context: Context, blob_id: int) -> None:
    """The bytes are placed: queue what comes next. Call after the transaction that made the
    document; a lost call is picked up by ``resume_pending``."""
    if not context.records.runs(blob_id):
        context.records.finish(blob_id, "store", DONE)
    advance(context, blob_id)
