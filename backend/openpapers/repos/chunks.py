"""``chunk``, ``chunk_embedding`` and ``embed_model`` as the pipeline writes them."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Select, delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..pipeline.rows import ChunkRow, PendingChunk
from ._pipeline_tables import chunk, chunk_embedding, embed_model


def replace(session: Session, blob_id: int, recipe: int, rows: Sequence[ChunkRow]) -> None:
    """Q-replace-chunks: unique ``chunk (blob_id, recipe, ordinal)``. Vectors go by cascade.

    Chunks of an older recipe go too: a search must not find a blob's text twice.
    """
    session.execute(delete(chunk).where(chunk.c.blob_id == blob_id))
    if not rows:
        return
    session.execute(
        insert(chunk),
        [
            {
                "blob_id": blob_id,
                "recipe": recipe,
                "ordinal": row.ordinal,
                "kind": row.kind,
                "heading": row.heading,
                "page_from": row.page_from,
                "page_to": row.page_to,
                "elements": list(row.elements),
                "text": row.text,
                "token_count": row.token_count,
                "needs_embedding": True,
            }
            for row in rows
        ],
    )


def pending_statement(blob_id: int, limit: int) -> Select[int, str, str]:
    """Q-embed: partial ``chunk (id) WHERE needs_embedding``, or the blob's part of
    ``chunk (blob_id, recipe, ordinal)``."""
    return (
        select(chunk.c.id, chunk.c.heading, chunk.c.text)
        .where(chunk.c.needs_embedding, chunk.c.blob_id == blob_id)
        .order_by(chunk.c.id)
        .limit(limit)
    )


def pending(session: Session, blob_id: int, limit: int) -> list[PendingChunk]:
    """The next chunks of a blob that have no vector."""
    return [
        PendingChunk(r.id, r.heading, r.text)
        for r in session.execute(pending_statement(blob_id, limit))
    ]


def save_vectors(
    session: Session,
    *,
    model: str,
    revision: str,
    dim: int,
    vectors: Sequence[tuple[int, Sequence[float]]],
) -> None:
    """Store the vectors and clear ``needs_embedding``: one statement each, whatever the count.

    Unique ``embed_model (name)``, the keys of ``chunk_embedding`` and ``chunk``.
    """
    made = insert(embed_model).values(name=model, revision=revision, dim=dim)
    model_id = session.execute(
        made.on_conflict_do_update(
            index_elements=[embed_model.c.name], set_={"revision": revision, "dim": dim}
        ).returning(embed_model.c.id)
    ).scalar_one()
    stored = insert(chunk_embedding).values(
        [{"chunk_id": i, "model_id": model_id, "embedding": list(v)} for i, v in vectors]
    )
    session.execute(
        stored.on_conflict_do_update(
            index_elements=[chunk_embedding.c.chunk_id],
            set_={"model_id": stored.excluded.model_id, "embedding": stored.excluded.embedding},
        )
    )
    session.execute(
        update(chunk).where(chunk.c.id.in_([i for i, _ in vectors])).values(needs_embedding=False)
    )
