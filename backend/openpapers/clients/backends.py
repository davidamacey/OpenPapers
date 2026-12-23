"""Which engine does each job, chosen by settings (plan 01, section 4.4).

Call sites take the protocol and ask a factory here, so swapping an engine changes a setting and
nothing else. A choice whose engine is not written yet is refused by name.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from ..ocr_plugin import run_ocr, run_openprocessor_ocr
from ..pipeline.embedder import Embedder, FastEmbedder
from ..settings import Settings

__all__ = [
    "BackendNotBuilt",
    "Embedder",
    "LocalLlmEndpoint",
    "OcrBackend",
    "Reranker",
    "embedder",
    "local_llm",
    "ocr_backend",
    "reranker",
]


class BackendNotBuilt(ValueError):
    """A setting names an engine this version does not have."""


class OcrBackend(Protocol):
    """Write a searchable PDF of ``source`` (a PDF or an image) to ``target``."""

    def __call__(self, source: Path, target: Path, *, image: bool, pages: int) -> None: ...


class Reranker(Protocol):
    """A score for each passage against the question."""

    def rerank(self, query: str, passages: Sequence[str]) -> list[float]: ...


@dataclass(frozen=True)
class LocalLlmEndpoint:
    """A local OpenAI-compatible server and the model to ask it for."""

    url: str
    model: str


def ocr_backend(settings: Settings) -> OcrBackend:
    """``OPENPAPERS_OCR_ENGINE``."""
    return run_openprocessor_ocr if settings.ocr_engine == "openprocessor" else run_ocr


def embedder(settings: Settings) -> Embedder:
    """``OPENPAPERS_EMBED_BACKEND``; loading the model takes seconds."""
    if settings.embed_backend != "fastembed":
        raise BackendNotBuilt(f"OPENPAPERS_EMBED_BACKEND={settings.embed_backend} is not built")
    return FastEmbedder(settings)


def reranker(settings: Settings) -> Reranker | None:
    """``OPENPAPERS_RERANK_BACKEND``; None when off."""
    if settings.rerank_backend != "off":
        raise BackendNotBuilt(f"OPENPAPERS_RERANK_BACKEND={settings.rerank_backend} is not built")
    return None


def local_llm(settings: Settings) -> LocalLlmEndpoint | None:
    """``OPENPAPERS_LOCAL_LLM_URL``; None when empty, which is off."""
    if not settings.local_llm_url:
        return None
    if not settings.local_llm_model:
        raise ValueError("OPENPAPERS_LOCAL_LLM_URL needs OPENPAPERS_LOCAL_LLM_MODEL")
    return LocalLlmEndpoint(settings.local_llm_url, settings.local_llm_model)
