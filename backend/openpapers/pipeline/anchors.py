"""Chunks of a DoclingDocument with the place of every element on its page (plan 10.1 and 12.1).

The chunking is docling-core's ``HybridChunker`` with the Markdown table serializer, which repeats a
split table's header (https://docling-project.github.io/docling/concepts/chunking/ and
.../examples/advanced_chunking_and_serialization/). What is ours: boxes as ``[x0, y0, x1, y1]`` from
the top left, 0 to 1, whatever corner ``prov.bbox.coord_origin`` says, and the rows of a split
table narrowed by their cells' boxes.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, cast

from docling_core.transforms.chunker.doc_chunk import DocChunk
from docling_core.transforms.chunker.hierarchical_chunker import (
    ChunkingDocSerializer,
    ChunkingSerializerProvider,
)
from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from docling_core.transforms.serializer.base import BaseDocSerializer
from docling_core.transforms.serializer.markdown import MarkdownTableSerializer
from docling_core.types.doc.base import BoundingBox
from docling_core.types.doc.common.reference import ProvenanceItem, RefItem
from docling_core.types.doc.document import DoclingDocument
from docling_core.types.doc.items.node import DocItem
from docling_core.types.doc.items.table.table import TableItem
from docling_core.types.doc.items.text import TextItem, TitleItem
from docling_core.types.doc.labels import DocItemLabel

from .rows import ChunkRow

# For an element with no provenance: the first page, all of it.
WHOLE_PAGE = [0.0, 0.0, 1.0, 1.0]
_DIGITS = 5

Element = dict[str, Any]


class _MarkdownTables(ChunkingSerializerProvider):
    def get_serializer(self, doc: DoclingDocument) -> BaseDocSerializer:
        return ChunkingDocSerializer(doc=doc, table_serializer=MarkdownTableSerializer())


def _normalise(bbox: BoundingBox, document: DoclingDocument, page_no: int) -> list[float]:
    page = document.pages.get(page_no)
    if page is None or page.size.width <= 0 or page.size.height <= 0:
        return WHOLE_PAGE
    width, height = page.size.width, page.size.height
    top = bbox.to_top_left_origin(page_height=height)
    xs = sorted((top.l / width, top.r / width))
    ys = sorted((top.t / height, top.b / height))
    return [round(min(max(v, 0.0), 1.0), _DIGITS) for v in (xs[0], ys[0], xs[1], ys[1])]


def _element(document: DoclingDocument, text: str, prov: ProvenanceItem | None) -> Element:
    if prov is None:
        return {"text": text, "page": 1, "box": WHOLE_PAGE}
    box = _normalise(prov.bbox, document, prov.page_no)
    return {"text": text, "page": prov.page_no, "box": box}


def _flat(text: str) -> str:
    return " ".join(text.split())


def _narrowed(document: DoclingDocument, table: TableItem, text: str) -> list[float] | None:
    """The box of the body cells that ``text`` holds, when it holds only some of them.

    A table that does not fit is split into groups of rows, or of columns, each under the header
    again: a line of the piece is then a run of one row's cells.
    """
    grid = table.data.grid
    header = {i for i, row in enumerate(grid) if any(cell.column_header for cell in row)} or {0}
    body = [row for i, row in enumerate(grid) if i not in header]
    lines = [
        [_flat(cell) for cell in line.strip().strip("|").split("|")]
        for line in text.splitlines()
        if line.lstrip().startswith("|")
    ]
    matched = [
        cell
        for row in body
        for cells in lines
        for start in range(len(row) - len(cells) + 1)
        if [_flat(c.text) for c in row[start : start + len(cells)]] == cells
        for cell in row[start : start + len(cells)]
    ]
    if not matched or len(matched) >= sum(map(len, body)) or not table.prov:
        return None
    page_no = table.prov[0].page_no
    boxes = [_normalise(cell.bbox, document, page_no) for cell in matched if cell.bbox is not None]
    if len(boxes) != len(matched):
        return None
    left, top, right, bottom = zip(*boxes, strict=True)
    return [min(left), min(top), max(right), max(bottom)]


def _of_table(document: DoclingDocument, table: TableItem, piece: str | None) -> Iterator[Element]:
    text = piece if piece is not None else table.export_to_markdown(doc=document)
    element = _element(document, text, table.prov[0] if table.prov else None)
    box = _narrowed(document, table, text)
    yield element if box is None else {**element, "box": box}


def _of_text(document: DoclingDocument, item: TextItem, piece: str | None) -> Iterator[Element]:
    """One element per provenance: an item that runs over a page break has two."""
    start, end = 0, len(item.text)
    if piece is not None and piece.strip() != item.text.strip():
        start = item.text.find(piece.strip())
        if start < 0:
            yield _element(document, piece, item.prov[0] if item.prov else None)
            return
        end = start + len(piece.strip())
    found = False
    for prov in item.prov:
        first, last = max(prov.charspan[0], start), min(prov.charspan[1], end)
        if last > first and (text := item.text[first:last].strip()):
            found = True
            yield _element(document, text, prov)
    if not found:
        yield _element(document, item.text[start:end], item.prov[0] if item.prov else None)


def _elements(document: DoclingDocument, items: list[DocItem], text: str) -> list[Element]:
    # A chunk of one item may be a piece of it; then only the chunk's own words are its element.
    piece = text if len(items) == 1 else None
    elements: list[Element] = []
    for item in items:
        if isinstance(item, TableItem):
            elements.extend(_of_table(document, item, piece))
        elif isinstance(item, TextItem):
            elements.extend(_of_text(document, item, piece))
    return elements or [_element(document, text, items[0].prov[0] if items[0].prov else None)]


def _kind(items: list[DocItem]) -> str:
    if all(isinstance(item, TableItem) for item in items):
        return "table"
    if all(item.label == DocItemLabel.CAPTION for item in items):
        return "caption"
    return "text"


def _pages(elements: list[Element]) -> tuple[int, int]:
    pages = [element["page"] for element in elements]
    return min(pages), max(pages)


def chunk_document(document: DoclingDocument, tokenizer: BaseTokenizer) -> list[ChunkRow]:
    """The title chunk (when the document has one), then the chunks in reading order.

    The title is the one the document states, never a person's title for it: a blob's chunks are
    shared by everybody who holds the same bytes.
    """
    rows: list[ChunkRow] = []
    title = next((item for item in document.texts if isinstance(item, TitleItem)), None)
    if title is not None and title.text.strip():
        elements = list(_of_text(document, title, None))
        tokens = tokenizer.count_tokens(title.text)
        rows.append(ChunkRow(0, "title", "", *_pages(elements), elements, title.text, tokens))
    chunker = HybridChunker(
        tokenizer=tokenizer, merge_peers=True, serializer_provider=_MarkdownTables()
    )
    for chunk in chunker.chunk(dl_doc=document):
        # The chunker hands back bare DocItems (it copies chunks through JSON): find the real ones.
        meta = cast("DocChunk", chunk).meta
        items = [RefItem(cref=ref.self_ref).resolve(document) for ref in meta.doc_items]
        elements = _elements(document, items, chunk.text)
        first_page, last_page = _pages(elements)
        rows.append(
            ChunkRow(
                ordinal=len(rows),
                kind=_kind(items),
                heading=" > ".join(meta.headings or []),
                page_from=first_page,
                page_to=last_page,
                elements=elements,
                text=chunk.text,
                token_count=tokenizer.count_tokens(chunker.contextualize(chunk)),
            )
        )
    return rows
