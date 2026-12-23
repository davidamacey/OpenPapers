"""The embedding model and its tokenizer on the CPU, from the local model folder.

fastembed with ``specific_model_path`` and ``local_files_only``: nothing is downloaded here
(both documented on ``TextEmbedding.__init__`` in fastembed 0.10.0, ``text/onnx_embedding.py``).
The revision and the folder layout are OpenSuite's, whose model folder is shared.

Provenance: the loading copied from OpenSuite's portal/embed/fastembed_embedder.py (commit 4752f1a).
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from fastembed import TextEmbedding
from transformers import AutoTokenizer

from ..settings import Settings

# The commit of Qdrant/bge-small-en-v1.5-onnx-Q, the ONNX export fastembed uses for the model.
PINNED_REVISION = "aa8f8b060edb00e03bfdd08813a2949946c8ba55"
# Room for the heading path under the model's 512 (plan 10.1).
CHUNK_TOKENS = 450
BATCH = 256
THREADS = 4


class Embedder(Protocol):
    """A loaded model."""

    @property
    def model_name(self) -> str:
        """``embed_model.name``."""

    @property
    def revision(self) -> str: ...

    @property
    def dim(self) -> int: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def revision_of(settings: Settings) -> str:
    return settings.embed_revision or PINNED_REVISION


def model_folder(settings: Settings) -> Path:
    """``<models_dir>/<model name without its organisation>/<revision>``."""
    folder = settings.models_dir / settings.embed_model.rsplit("/", 1)[-1] / revision_of(settings)
    if not folder.is_dir():
        raise FileNotFoundError("no embedding weights: run scripts/fetch_embed_model.sh")
    return folder


def load_tokenizer(settings: Settings) -> BaseTokenizer:
    """The model's own tokenizer, for the chunker's token count."""
    # The folder is that revision already; naming it keeps a repo id from floating.
    tokenizer = AutoTokenizer.from_pretrained(
        model_folder(settings), revision=PINNED_REVISION, local_files_only=True
    )
    return HuggingFaceTokenizer(tokenizer=tokenizer, max_tokens=CHUNK_TOKENS)


class FastEmbedder:
    """fastembed on the CPU; implements :class:`Embedder` and search's query side."""

    def __init__(self, settings: Settings) -> None:
        # The tokenizer's thread pool otherwise takes every core of the host.
        os.environ["RAYON_NUM_THREADS"] = str(THREADS)
        self._model = TextEmbedding(
            model_name=settings.embed_model,
            specific_model_path=str(model_folder(settings)),
            threads=THREADS,
            providers=["CPUExecutionProvider"],
            local_files_only=True,
        )
        self.model_name = settings.embed_model
        self.revision = revision_of(settings)
        self.dim: int = self._model.embedding_size

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._model.embed(list(texts), batch_size=BATCH)]

    def _query(self, text: str) -> list[float]:
        return list(next(iter(self._model.query_embed(text))).tolist())

    async def embed_query(self, text: str) -> list[float]:
        """The vector of a search (with the model's query prefix), off the event loop."""
        return await asyncio.to_thread(self._query, text)
