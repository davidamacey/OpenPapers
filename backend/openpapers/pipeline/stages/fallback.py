"""The text of a format nothing else reads, from Tika, as one chunk (plan 10.1).

It has no pages, so the chunk has no page anchor: page 0 and no elements. With no element Ask has
nothing to send, so a whole file never leaves the house this way; search finds it by its words.
"""

from __future__ import annotations

from ..context import Context
from ..rows import BlobFacts, ChunkRow

# The generated search column holds at most 1 MB of tsvector; this stays well below it.
# https://www.postgresql.org/docs/18/textsearch-limitations.html
MAX_CHARS = 200_000


def run(context: Context, blob: BlobFacts) -> None:
    if context.tika is None:
        return
    text = context.tika.text(context.paths.blob(blob.hex)).replace("\0", "")[:MAX_CHARS].strip()
    rows = []
    if text:
        tokens = context.tokenizer().count_tokens(text)
        rows.append(ChunkRow(0, "text", "", 0, 0, [], text, tokens))
    context.records.replace_chunks(blob.id, blob.recipe, rows)
