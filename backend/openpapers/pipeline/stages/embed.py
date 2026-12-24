"""``embed``: a vector for every chunk that has none. The heading path leads the text."""

from __future__ import annotations

from ..context import Context
from ..embedder import BATCH
from ..rows import BlobFacts


def run(context: Context, blob: BlobFacts) -> None:
    records = context.records
    embedder = context.embedder()
    while batch := records.pending_chunks(blob.id, BATCH):
        texts = [f"{c.heading}\n{c.text}" if c.heading else c.text for c in batch]
        records.save_vectors(
            model=embedder.model_name,
            revision=embedder.revision,
            dim=embedder.dim,
            vectors=list(zip((c.id for c in batch), embedder.embed(texts), strict=True)),
        )
