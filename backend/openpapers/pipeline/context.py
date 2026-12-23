"""Everything a stage works with. One per worker process; tests build their own."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Protocol

from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from ..clients.docling import DoclingClient
from ..clients.engine import AnalyzeResult, EngineClient, MailResult, StoreResult
from ..clients.gotenberg import GotenbergClient
from ..db.session import database_url
from ..ocr_plugin import run_ocr
from ..settings import Settings
from .embedder import Embedder, FastEmbedder, load_tokenizer
from .paths import StorePaths
from .records import Records, SqlRecords

CONNECT_TIMEOUT_S = 3
# Longer than a request's: a worker replaces thousands of pages or chunks at once.
STATEMENT_TIMEOUT_MS = 60_000


class Engine(Protocol):
    """``clients.engine.EngineClient``."""

    def store(self, path: Path) -> StoreResult: ...
    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeResult: ...
    def mail(self, sha256: str) -> MailResult: ...


class Converter(Protocol):
    """``clients.gotenberg.GotenbergClient``."""

    def office_to_pdf(self, source: Path, extension: str, target: Path) -> None: ...
    def html_to_pdf(self, html: bytes, target: Path) -> None: ...
    def markdown_to_pdf(self, markdown: bytes, target: Path) -> None: ...


class Layout(Protocol):
    """``clients.docling.DoclingClient``."""

    def convert(self, pdf: Path) -> dict[str, Any]: ...


class Ocr(Protocol):
    """``ocr_plugin.run_ocr``."""

    def __call__(self, source: Path, target: Path, *, image: bool, pages: int) -> None: ...


@dataclass
class Context:
    """The pipeline's dependencies."""

    records: Records
    paths: StorePaths
    engine: Engine
    gotenberg: Converter
    docling: Layout | None
    max_pages: int
    tokenizer: Callable[[], BaseTokenizer]
    embedder: Callable[[], Embedder]
    # Queue a stage of a blob.
    enqueue: Callable[[str, int], None]
    ocr: Ocr = run_ocr


def build_context(settings: Settings, enqueue: Callable[[str, int], None]) -> Context:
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

    @cache
    def tokenizer() -> BaseTokenizer:
        return load_tokenizer(settings)

    @cache
    def embedder() -> Embedder:
        return FastEmbedder(settings)

    return Context(
        records=SqlRecords(sessionmaker(database, expire_on_commit=False)),
        paths=StorePaths(Path(settings.store_dir)),
        engine=EngineClient(
            settings.store_dir,
            timeout_s=settings.engine_timeout_s,
            memory_mb=settings.engine_memory_mb,
        ),
        gotenberg=GotenbergClient(
            settings.gotenberg_url,
            password=password.get_secret_value() if password else None,
        ),
        docling=docling,
        max_pages=settings.max_pages,
        tokenizer=tokenizer,
        embedder=embedder,
        enqueue=enqueue,
    )
