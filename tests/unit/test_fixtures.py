"""The committed test documents hold what the tests and the relevance set say they hold."""

from __future__ import annotations

import email
import json
import zipfile
from email.policy import default
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from conftest import ROOT
from scripts import fixture_content as content

DOCS = ROOT / "tests/fixtures/docs"


def page_texts(name: str) -> list[str]:
    """The text of each page or slide, or of the whole document where it has no pages."""
    path = DOCS / name
    if path.suffix == ".pdf":
        document = pdfium.PdfDocument(path)
        texts = [page.get_textpage().get_text_range() for page in document]
        document.close()
        return texts
    if path.suffix == ".docx":
        return ["\n".join(paragraph.text for paragraph in Document(str(path)).paragraphs)]
    if path.suffix == ".xlsx":
        rows = load_workbook(path).worksheets[0].iter_rows(values_only=True)
        return ["\n".join(" ".join(map(str, row)) for row in rows)]
    if path.suffix == ".pptx":
        return [
            "\n".join(shape.text_frame.text for shape in slide.shapes if shape.has_text_frame)
            for slide in Presentation(str(path)).slides
        ]
    if path.suffix == ".eml":
        message = email.message_from_bytes(path.read_bytes(), policy=default)
        body = message.get_body(preferencelist=("plain",))
        assert body is not None
        return [body.get_content()]
    return [path.read_text(encoding="utf-8")]


def test_the_relevance_set_has_forty_questions_and_is_written_out() -> None:
    written = json.loads((DOCS / "relevance.json").read_text(encoding="utf-8"))

    assert len(written) == 40
    assert written == [vars(question) for question in content.RELEVANCE]


@pytest.mark.parametrize("question", content.RELEVANCE, ids=lambda q: q.question)
def test_each_answer_is_on_the_page_the_relevance_set_names(question: content.Question) -> None:
    text = " ".join(page_texts(question.document)[question.page - 1].split())

    assert question.answer in text


def test_the_known_sentence_is_on_page_three_and_the_table_runs_over_two_pages() -> None:
    pages = page_texts("report.pdf")

    assert content.KNOWN_SENTENCE in pages[2]
    assert len(pages) == len(content.HANDBOOK) + 2
    assert all("Job" in page and "Month" in page for page in pages[-2:])


def test_the_scan_has_two_pages_and_no_text() -> None:
    assert page_texts("scanned.pdf") == ["", ""]


def test_the_rotated_page_is_stored_rotated() -> None:
    document = pdfium.PdfDocument(DOCS / "rotated.pdf")

    assert [page.get_rotation() for page in document] == [0, 90]
    document.close()


def test_both_rotated_pages_draw_their_text_on_the_page() -> None:
    document = pdfium.PdfDocument(DOCS / "rotated.pdf")

    for page in document:
        # Characters and the page box are both in the unrotated page's own space.
        _, _, width, height = page.get_mediabox()
        text = page.get_textpage()
        boxes = [text.get_charbox(n) for n in range(text.count_chars())]
        assert boxes
        assert all(0 <= x0 <= x1 <= width and 0 <= y0 <= y1 <= height for x0, y0, x1, y1 in boxes)
    document.close()


def test_the_mail_has_a_picture_an_attachment_and_a_script() -> None:
    message = email.message_from_bytes((DOCS / "mail.eml").read_bytes(), policy=default)

    assert [part.get_filename() for part in message.iter_attachments()] == ["invoice.pdf"]
    assert [p.get_content_type() for p in message.walk()].count("image/png") == 1
    html = message.get_body(preferencelist=("html",))
    assert html is not None
    assert "<script>" in html.get_content()


def test_the_hostile_files_are_what_their_names_say() -> None:
    hostile: Path = DOCS / "hostile"
    for name in ("truncated.pdf", "encrypted.pdf"):
        with pytest.raises(pdfium.PdfiumError):
            pdfium.PdfDocument(hostile / name)
    many = pdfium.PdfDocument(hostile / "many_pages.pdf")
    assert len(many) == 10_000
    many.close()
    with zipfile.ZipFile(hostile / "bomb.docx") as bomb:
        entry = bomb.getinfo("word/document.xml")
    assert entry.file_size / entry.compress_size > 500
