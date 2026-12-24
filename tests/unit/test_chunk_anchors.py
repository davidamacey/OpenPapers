"""Chunks keep where their words are on the page, whichever corner the boxes are measured from."""

from __future__ import annotations

from typing import Any

from docling_core.transforms.chunker.tokenizer.base import BaseTokenizer
from docling_core.types.doc.base import BoundingBox, CoordOrigin, Size
from docling_core.types.doc.common.reference import ProvenanceItem
from docling_core.types.doc.document import DoclingDocument
from docling_core.types.doc.items.table.table_data import TableCell, TableData
from docling_core.types.doc.labels import DocItemLabel

from openpapers.pipeline.anchors import WHOLE_PAGE, chunk_document
from openpapers.pipeline.geometry import Geometry, document_from_geometry

PAGE = Size(width=600.0, height=800.0)


class WordTokenizer(BaseTokenizer):
    """One token per word: enough for the chunker, with no model files."""

    max_tokens: int = 450

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def get_max_tokens(self) -> int:
        return self.max_tokens

    def get_tokenizer(self) -> Any:
        return self.count_tokens


def _document() -> DoclingDocument:
    document = DoclingDocument(name="test")
    document.add_page(page_no=1, size=PAGE)
    return document


def _add(document: DoclingDocument, text: str, box: BoundingBox) -> None:
    document.add_text(
        label=DocItemLabel.PARAGRAPH,
        text=text,
        prov=ProvenanceItem(page_no=1, bbox=box, charspan=(0, len(text))),
    )


def test_both_coordinate_origins_give_the_same_box() -> None:
    top_left = BoundingBox(l=60, t=80, r=300, b=120, coord_origin=CoordOrigin.TOPLEFT)
    bottom_left = BoundingBox(l=60, t=720, r=300, b=680, coord_origin=CoordOrigin.BOTTOMLEFT)
    boxes = []
    for box in (top_left, bottom_left):
        document = _document()
        _add(document, "The boiler was serviced in May.", box)
        [chunk] = chunk_document(document, WordTokenizer())
        boxes.append(chunk.elements[0]["box"])

    assert boxes == [[0.1, 0.1, 0.5, 0.15], [0.1, 0.1, 0.5, 0.15]]


def test_each_paragraph_of_a_chunk_is_its_own_element() -> None:
    document = _document()
    _add(document, "First paragraph.", BoundingBox(l=0, t=0, r=600, b=80))
    _add(document, "Second paragraph.", BoundingBox(l=0, t=400, r=600, b=800))
    [chunk] = chunk_document(document, WordTokenizer())

    assert [(e["text"], e["page"], e["box"]) for e in chunk.elements] == [
        ("First paragraph.", 1, [0.0, 0.0, 1.0, 0.1]),
        ("Second paragraph.", 1, [0.0, 0.5, 1.0, 1.0]),
    ]
    assert (chunk.page_from, chunk.page_to, chunk.kind, chunk.ordinal) == (1, 1, "text", 0)


def test_the_documents_title_is_its_own_chunk_and_heads_the_others() -> None:
    document = _document()
    document.add_title(
        text="Boiler report",
        prov=ProvenanceItem(page_no=1, bbox=BoundingBox(l=0, t=0, r=300, b=40), charspan=(0, 13)),
    )
    _add(document, "Pressure was low.", BoundingBox(l=0, t=80, r=600, b=120))
    title, body = chunk_document(document, WordTokenizer())

    assert (title.kind, title.text, title.ordinal) == ("title", "Boiler report", 0)
    assert title.elements[0]["box"] == [0.0, 0.0, 0.5, 0.05]
    assert (body.heading, body.ordinal) == ("Boiler report", 1)


def test_a_piece_of_a_long_paragraph_carries_its_own_words() -> None:
    document = _document()
    words = " ".join(f"word{i}." for i in range(30))
    _add(document, words, BoundingBox(l=0, t=0, r=600, b=800))
    chunks = chunk_document(document, WordTokenizer(max_tokens=10))

    assert len(chunks) > 1
    assert [c.elements[0]["text"] for c in chunks] == [c.text for c in chunks]
    assert all(c.token_count <= 10 for c in chunks)


def _cell(text: str, row: int, column: int, *, header: bool = False) -> TableCell:
    return TableCell(
        text=text,
        bbox=BoundingBox(l=column * 100, t=100 + row * 40, r=column * 100 + 90, b=130 + row * 40),
        start_row_offset_idx=row,
        end_row_offset_idx=row + 1,
        start_col_offset_idx=column,
        end_col_offset_idx=column + 1,
        column_header=header,
    )


def test_a_row_group_of_a_split_table_is_narrowed_to_its_rows() -> None:
    rows = [("Item", "Cost"), ("Pump", "120"), ("Valve", "45"), ("Pipe", "15")]
    cells = [
        _cell(text, r, c, header=r == 0) for r, row in enumerate(rows) for c, text in enumerate(row)
    ]
    document = _document()
    document.add_table(
        data=TableData(num_rows=4, num_cols=2, table_cells=cells),
        prov=ProvenanceItem(page_no=1, bbox=BoundingBox(l=0, t=100, r=190, b=250), charspan=(0, 0)),
    )
    # Room for the header and one row (five words each, pipes and dashes included).
    chunks = chunk_document(document, WordTokenizer(max_tokens=15))

    assert {c.kind for c in chunks} == {"table"}
    # Each piece covers its own row, not the header and not the whole table.
    assert [c.elements[0]["box"] for c in chunks] == [
        [0.0, 0.175, 0.31667, 0.2125],
        [0.0, 0.225, 0.31667, 0.2625],
        [0.0, 0.275, 0.31667, 0.3125],
    ]


def test_a_column_group_of_a_split_table_is_narrowed_to_its_cells() -> None:
    rows = [("Item", "Cost"), ("Pump", "120")]
    cells = [
        _cell(text, r, c, header=r == 0) for r, row in enumerate(rows) for c, text in enumerate(row)
    ]
    document = _document()
    document.add_table(
        data=TableData(num_rows=2, num_cols=2, table_cells=cells),
        prov=ProvenanceItem(page_no=1, bbox=BoundingBox(l=0, t=100, r=190, b=150), charspan=(0, 0)),
    )
    # Too little room for one whole row: the chunker splits between the columns.
    chunks = chunk_document(document, WordTokenizer(max_tokens=10))

    assert [c.elements[0]["box"] for c in chunks] == [
        [0.0, 0.175, 0.15, 0.2125],
        [0.16667, 0.175, 0.31667, 0.2125],
    ]


def test_text_that_has_no_place_on_a_page_still_has_one_element() -> None:
    document = DoclingDocument(name="test")
    document.add_text(label=DocItemLabel.PARAGRAPH, text="No provenance.")
    [chunk] = chunk_document(document, WordTokenizer())

    assert chunk.elements == [{"text": "No provenance.", "page": 1, "box": WHOLE_PAGE}]


def test_geometry_lines_become_paragraphs_with_their_boxes() -> None:
    geometry = Geometry.model_validate(
        {
            "pages": [
                {
                    "n": 1,
                    "w_pt": 600,
                    "h_pt": 800,
                    "lines": [
                        {"t": "The first line", "b": [0.1, 0.1, 0.5, 0.12]},
                        {"t": "goes on here.", "b": [0.1, 0.125, 0.46667, 0.145]},
                        {"t": "A new paragraph.", "b": [0.1, 0.25, 0.53333, 0.27]},
                    ],
                }
            ]
        }
    )
    [chunk] = chunk_document(document_from_geometry(geometry), WordTokenizer())

    assert [(e["text"], e["box"]) for e in chunk.elements] == [
        ("The first line goes on here.", [0.1, 0.1, 0.5, 0.145]),
        ("A new paragraph.", [0.1, 0.25, 0.53333, 0.27]),
    ]
