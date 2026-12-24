"""Everything a stage works with. One per worker process; tests build their own."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import timedelta
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from ..clients import gpu_lease
from ..clients.backends import OcrBackend, ocr_backend
from ..clients.backends import embedder as embedding_backend
from ..clients.docling import DoclingClient
from ..clients.engine import EngineClient, Limits
from ..clients.engine_models import AnalyzeOutput, MailOutput, SheetOutput, StoreOutput
from ..clients.gotenberg import GotenbergClient
from ..clients.tika import TikaClient
from ..db.session import database_url
from ..ocr_plugin import run_ocr
from ..repos import blobs
from ..settings import Settings
from .catalogue import Catalogue, SqlCatalogue
from .embedder import Embedder, load_tokenizer
from .paths import StorePaths
from .records import Records, SqlRecords
from .slots import single_slot

CONNECT_TIMEOUT_S = 3
# Longer than a request's: a worker replaces thousands of pages or chunks at once.
STATEMENT_TIMEOUT_MS = 60_000
LAYOUT_SLOT = "openpapers:layout"
# On top of Docling's own limit: sending the file and reading the answer.
SLOT_GRACE_S = 300
# Documents added within this time tell an upload of one file from a batch.
SINGLE_UPLOAD_WINDOW = timedelta(minutes=10)


class Engine(Protocol):
    """``clients.engine.EngineClient``."""

    def store(self, path: Path) -> StoreOutput: ...
    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeOutput: ...
    def sheet(self, sha256: str, recipe: int) -> SheetOutput: ...
    def mail(self, sha256: str) -> MailOutput: ...


class Converter(Protocol):
    """``clients.gotenberg.GotenbergClient``."""

    def office_to_pdf(self, source: Path, extension: str, target: Path) -> None: ...
    def html_to_pdf(self, html: bytes, target: Path) -> None: ...
    def markdown_to_pdf(self, markdown: bytes, target: Path) -> None: ...


class Layout(Protocol):
    """``clients.docling.DoclingClient``."""

    def convert(self, pdf: Path) -> dict[str, Any]: ...


class TextExtractor(Protocol):
    """``clients.tika.TikaClient``."""

    def text(self, source: Path) -> str: ...


class Enqueue(Protocol):
    """Queue a stage of a blob, now or after ``delay_s``."""

    def __call__(self, stage: str, blob_id: int, *, delay_s: int = 0) -> None: ...


@dataclass(frozen=True)
class OcrGate:
    """When an OCR engine that uses a graphics card may be asked (plan 10.3)."""

    # Whether the engine's card is reserved now.
    reserved: Callable[[], bool]
    # Whether a blob is a single upload that somebody waits for.
    interactive: Callable[[int], bool]
    # After waiting this long the fallback reads the scan.
    max_wait: timedelta


@dataclass
class Context:
    """The pipeline's dependencies."""

    records: Records
    catalogue: Catalogue
    paths: StorePaths
    engine: Engine
    gotenberg: Converter
    docling: Layout | None
    max_pages: int
    tokenizer: Callable[[], BaseTokenizer]
    embedder: Callable[[], Embedder]
    enqueue: Enqueue
    date_order: str = "MDY"
    ocr: OcrBackend = run_ocr
    ocr_fallback: OcrBackend = run_ocr
    # None: ``ocr`` needs no graphics card, so nothing is waited for.
    ocr_gate: OcrGate | None = None
    tika: TextExtractor | None = None
    layout_slot: Callable[[], AbstractContextManager[None]] = nullcontext


def engine_client(settings: Settings) -> EngineClient:
    """``papers-engine`` under the limits of the settings (plan section 10.2)."""
    return EngineClient(
        settings.store_dir,
        Limits(
            timeout_s=settings.engine_timeout_s,
            memory_mb=settings.engine_memory_mb,
            max_pages=settings.max_pages,
            max_upload_mb=settings.max_upload_mb,
        ),
    )


def build_context(settings: Settings, enqueue: Enqueue) -> Context:
    """The real dependencies. The model and the tokenizer load on first use."""
    database = create_engine(
        database_url(settings),
        pool_size=2,
        max_overflow=0,
        pool_timeout=10,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_S,
            "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
        },
    )
    password = settings.gotenberg_password
    docling = None
    if settings.docling_url:
        docling = DoclingClient(settings.docling_url, timeout_s=settings.docling_timeout_s)

    broker = Redis.from_url(
        settings.redis_url,
        socket_timeout=CONNECT_TIMEOUT_S,
        socket_connect_timeout=CONNECT_TIMEOUT_S,
    )

    def layout_slot() -> AbstractContextManager[None]:
        hold_s = settings.docling_timeout_s + SLOT_GRACE_S
        return single_slot(broker, LAYOUT_SLOT, hold_s=hold_s)

    sessions = sessionmaker(database, expire_on_commit=False)

    def interactive(blob_id: int) -> bool:
        with sessions.begin() as session:
            return blobs.single_upload(session, blob_id, SINGLE_UPLOAD_WINDOW)

    gate = None
    if settings.ocr_engine == "openprocessor":
        gate = OcrGate(
            reserved=lambda: gpu_lease.reserved(
                settings.gpu_lease_status_cmd, settings.openprocessor_gpus
            ),
            interactive=interactive,
            max_wait=timedelta(hours=settings.ocr_max_wait_h),
        )

    @cache
    def tokenizer() -> BaseTokenizer:
        return load_tokenizer(settings)

    @cache
    def embedder() -> Embedder:
        return embedding_backend(settings)

    sessions = sessionmaker(database, expire_on_commit=False)
    return Context(
        records=SqlRecords(sessions),
        catalogue=SqlCatalogue(sessions),
        paths=StorePaths(Path(settings.store_dir)),
        engine=engine_client(settings),
        gotenberg=GotenbergClient(
            settings.gotenberg_url,
            password=password.get_secret_value() if password else None,
        ),
        docling=docling,
        tika=TikaClient(settings.tika_url) if settings.tika_url else None,
        max_pages=settings.max_pages,
        tokenizer=tokenizer,
        embedder=embedder,
        enqueue=enqueue,
        date_order=settings.date_order,
        layout_slot=layout_slot,
        ocr=ocr_backend(settings),
        ocr_gate=gate,
    )
