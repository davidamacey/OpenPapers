"""The engine's text geometry, and a DoclingDocument made from it when Docling gave none.

``geometry.json.zst`` is the engine's ``Geometry`` (``engine/papers_core/src/contract.rs``):
a line's box is in fractions of the displayed page, ``[x0, y0, x1, y1]`` from the top left. Only
the fields read here are declared. The document is built with docling-core's own methods
(``add_page``, ``add_text`` with a ``ProvenanceItem``), so one chunker serves both paths.
"""

from __future__ import annotations

from docling_core.types.doc.base import BoundingBox, CoordOrigin, Size
from docling_core.types.doc.common.reference import ProvenanceItem
from docling_core.types.doc.document import DoclingDocument
from docling_core.types.doc.labels import DocItemLabel
from pydantic import BaseModel

# A gap between two lines of more than this share of a line's height starts a paragraph.
PARAGRAPH_GAP = 0.7

Box = tuple[float, float, float, float]


class Line(BaseModel):
    """One line of text."""

    t: str
    b: Box


class PageGeometry(BaseModel):
    """The lines of one page."""

    n: int
    w_pt: float
    h_pt: float
    lines: list[Line]


class Geometry(BaseModel):
    """``geometry.json``."""

    pages: list[PageGeometry]


def _continues(box: Box, line: Box) -> bool:
    height = line[3] - line[1]
    gap = line[1] - box[3]
    overlaps = line[0] < box[2] and box[0] < line[2]
    return overlaps and -height < gap <= PARAGRAPH_GAP * height


def _paragraphs(lines: list[Line]) -> list[tuple[str, Box]]:
    found: list[tuple[list[str], Box]] = []
    previous: Box | None = None
    for line in lines:
        if not line.t.strip():
            continue
        if found and previous is not None and _continues(previous, line.b):
            words, box = found[-1]
            words.append(line.t.strip())
            joined = (
                min(box[0], line.b[0]),
                min(box[1], line.b[1]),
                max(box[2], line.b[2]),
                max(box[3], line.b[3]),
            )
            found[-1] = (words, joined)
        else:
            found.append(([line.t.strip()], line.b))
        previous = line.b
    return [(" ".join(words), box) for words, box in found]


def document_from_geometry(geometry: Geometry) -> DoclingDocument:
    """Paragraphs with their boxes: no headings and no tables, which only Docling finds."""
    document = DoclingDocument(name="geometry")
    for page in geometry.pages:
        document.add_page(page_no=page.n, size=Size(width=page.w_pt, height=page.h_pt))
        for text, (left, top, right, bottom) in _paragraphs(page.lines):
            box = BoundingBox(
                l=left * page.w_pt,
                t=top * page.h_pt,
                r=right * page.w_pt,
                b=bottom * page.h_pt,
                coord_origin=CoordOrigin.TOPLEFT,
            )
            document.add_text(
                label=DocItemLabel.PARAGRAPH,
                text=text,
                prov=ProvenanceItem(page_no=page.n, bbox=box, charspan=(0, len(text))),
            )
    return document
