"""The columns the pipeline's statements use, in one place (plan section 9).

Lightweight table references, not a second schema: the tables and their indexes are made by
``db/models.py`` and its migrations. Only columns that a statement here reads or writes are named.
"""

from __future__ import annotations

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Double,
    Integer,
    LargeBinary,
    SmallInteger,
    Text,
    column,
    table,
)
from sqlalchemy.dialects.postgresql import JSONB

blob = table(
    "blob",
    column("id", BigInteger),
    column("sha256", LargeBinary),
    column("size_bytes", BigInteger),
    column("mime", Text),
    column("kind", Text),
    column("page_count", Integer),
    column("recipe", SmallInteger),
    column("state", Text),
)

page = table(
    "page",
    column("blob_id", BigInteger),
    column("page_no", Integer),
    column("width_pt", Double),
    column("height_pt", Double),
    column("rotation", SmallInteger),
    column("text_source", Text),
    column("ocr_state", Text),
    column("phash", BigInteger),
)

chunk = table(
    "chunk",
    column("id", BigInteger),
    column("blob_id", BigInteger),
    column("recipe", SmallInteger),
    column("ordinal", Integer),
    column("kind", Text),
    column("heading", Text),
    column("page_from", Integer),
    column("page_to", Integer),
    column("elements", JSONB),
    column("text", Text),
    column("token_count", Integer),
    column("needs_embedding", Boolean),
)

chunk_embedding = table(
    "chunk_embedding",
    column("chunk_id", BigInteger),
    column("model_id", SmallInteger),
    column("embedding", VECTOR(384)),
)

embed_model = table(
    "embed_model",
    column("id", SmallInteger),
    column("name", Text),
    column("revision", Text),
    column("dim", Integer),
)

processing_run = table(
    "processing_run",
    column("id", BigInteger),
    column("blob_id", BigInteger),
    column("stage", Text),
    column("state", Text),
    column("attempts", Integer),
    column("error_code", Text),
    column("started_at", DateTime(timezone=True)),
    column("finished_at", DateTime(timezone=True)),
)

document = table(
    "document",
    column("id", BigInteger),
    column("owner_id", SmallInteger),
    column("source_id", SmallInteger),
    column("title", Text),
    column("current_blob_id", BigInteger),
    column("visibility", Text),
    column("parent_id", BigInteger),
    column("sensitive", Boolean),
    column("revision", Integer),
    column("updated_at", DateTime(timezone=True)),
    column("deleted_at", DateTime(timezone=True)),
)

document_version = table(
    "document_version",
    column("document_id", BigInteger),
    column("blob_id", BigInteger),
    column("version_no", Integer),
    column("filename", Text),
    column("created_by", SmallInteger),
)

doc_reader = table(
    "doc_reader",
    column("document_id", BigInteger),
    column("person_id", SmallInteger),
)
