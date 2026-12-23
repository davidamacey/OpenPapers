# Generated from contracts/engine/engine.schema.json by datamodel-codegen. Do not edit.

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field


class Attachment(BaseModel):
    """
    One attached file, already in the store.
    """

    filename: str
    """
    The name the message gives it, without any folder.
    """
    mime: str
    """
    Media type, decided from the bytes.
    """
    sha256: str
    """
    SHA-256 of the content.
    """


class Change(StrEnum):
    """
    How a file of a library differs from the manifest: `new` is not in it, `modified` has another
    size or modification time, `unchanged` has both as before, `removed` is no longer on disk.
    """

    new = "new"
    modified = "modified"
    unchanged = "unchanged"
    removed = "removed"


class Kind(StrEnum):
    """
    What a blob is, as the database column `blob.kind` stores it: a PDF, a raster image, an office
    document (also RTF and `OpenDocument`), an e-mail message, text (also Markdown and HTML) or
    anything else.
    """

    pdf = "pdf"
    image = "image"
    office = "office"
    email = "email"
    text = "text"
    other = "other"


class LimitKind(StrEnum):
    """
    Which limit of one call was hit (exit code 4).
    """

    time = "time"
    memory = "memory"


class MailHeaders(BaseModel):
    """
    The header lines of an e-mail.
    """

    cc: list[str]
    """
    The copy recipients.
    """
    date: str | None
    """
    The date in RFC 3339.
    """
    from_: Annotated[str | None, Field(alias="from")]
    """
    The sender, as `Name <address>`.
    """
    message_id: str | None
    """
    The `Message-ID` without angle brackets.
    """
    subject: str | None
    """
    The subject.
    """
    to: list[str]
    """
    The recipients.
    """


class MailOutput(BaseModel):
    """
    `mail`: the message taken apart.
    """

    attachments: list[Attachment]
    """
    The attached files.
    """
    body_html_path: str | None
    """
    The body as HTML, relative to the store; inline images are data URLs.
    """
    headers: MailHeaders
    """
    Header lines.
    """


class PageSummary(BaseModel):
    """
    One page in the answer of `analyze`.
    """

    chars: Annotated[int, Field(ge=0)]
    """
    Number of characters other than white space.
    """
    h_pt: float
    """
    Height of the page as displayed, in points (pixels for an image).
    """
    has_text: bool
    """
    Whether the page has any text.
    """
    n: Annotated[int, Field(ge=0)]
    """
    Page number, from 1.
    """
    rotation: Annotated[int, Field(ge=0, le=65535)]
    """
    Stored rotation in degrees clockwise: 0, 90, 180 or 270.
    """
    w_pt: float
    """
    Width of the page as displayed, in points (pixels for an image).
    """


class RefusalCode(StrEnum):
    """
    Why an input is refused (exit code 3): protected by a password; above the size or pixel limit;
    more pages than the limit; a container that expands far beyond its size; a file that ends before
    its format says it may; a file that cannot be parsed; an e-mail above the attachment limit;
    messages attached inside messages deeper than the limit.
    """

    encrypted = "encrypted"
    too_large = "too_large"
    too_many_pages = "too_many_pages"
    bomb = "bomb"
    truncated = "truncated"
    unreadable = "unreadable"
    too_many_attachments = "too_many_attachments"
    attachment_depth = "attachment_depth"


class ScanEntry(BaseModel):
    """
    `scan`: one line of NDJSON. With `--include <ext,ext,...>` only files with those extensions are
    read and listed, and only such files of the manifest can be reported as removed.
    """

    change: Change
    """
    What changed.
    """
    mtime: int
    """
    Modification time in whole seconds since 1970 (for a removed file, the manifest's).
    """
    rel_path: str
    """
    Path below the scanned folder, `/` separated.
    """
    sha256: str | None
    """
    SHA-256: computed for new and modified files, the manifest's for unchanged ones, none for
    removed ones and for files that could not be read.
    """
    size: Annotated[int, Field(ge=0)]
    """
    Size in bytes (for a removed file, the manifest's).
    """


class Sheet(BaseModel):
    """
    One sheet of a workbook, cut to what the viewer draws.
    """

    name: str
    """
    Its name.
    """
    rows: list[list[str]]
    """
    The cells' texts, row by row from the first; a row ends at its last cell with text.
    """
    total_columns: Annotated[int, Field(ge=0)]
    """
    Columns the file's sheet has, likewise.
    """
    total_rows: Annotated[int, Field(ge=0)]
    """
    Rows the file's sheet has, up to its last cell with text.
    """


class SheetGrid(BaseModel):
    """
    The content of `sheet.json`: a workbook's sheets in order.
    """

    sheets: list[Sheet]
    """
    The sheets that hold cells.
    """


class SheetOutput(BaseModel):
    """
    `sheet`: the grid is written.
    """

    derived: list[str]
    """
    The files written, relative to the store.
    """


class StoreOutput(BaseModel):
    """
    `store`: the file is in the store.
    """

    existed: bool
    """
    Whether the store already held this content.
    """
    kind: Kind
    """
    Kind of content.
    """
    mime: str
    """
    Media type, decided from the bytes.
    """
    sha256: str
    """
    SHA-256 of the content, lower-case hex.
    """
    size: Annotated[int, Field(ge=0)]
    """
    Size in bytes.
    """


class VerifyOutput(BaseModel):
    """
    `verify`: whether a blob still has the content its name says.
    """

    ok: bool
    """
    Whether its content matches its name.
    """
    present: bool
    """
    Whether the store holds it.
    """
    sha256: str
    """
    The blob asked about.
    """


class VersionOutput(BaseModel):
    """
    `version`.
    """

    name: str
    """
    The program.
    """
    pdfium: str
    """
    The `PDFium` build it is made for.
    """
    version: str
    """
    Its version.
    """


class Word(BaseModel):
    """
    One word of `geometry.json.zst`.
    """

    b: Annotated[list[float], Field(max_length=4, min_length=4)]
    """
    The box.
    """
    t: str
    """
    The text.
    """


class AnalyzeOutput(BaseModel):
    """
    `analyze`: the pages and the files written beside them.
    """

    derived: list[str]
    """
    The files written, relative to the store.
    """
    minhash: Annotated[list[int] | None, Field(max_length=128, min_length=128)]
    """
    `MinHash` of the text's word 5-shingles, for finding newer versions; none without text. The
    share of equal slots of two signatures estimates how alike the texts are.
    """
    pages: list[PageSummary]
    """
    The pages; empty when the content has none of its own (office, e-mail, text).
    """
    phash: int | None
    """
    Perceptual hash of the first page, for near-duplicate scans.
    """


class LimitHit(BaseModel):
    """
    Exit code 4.
    """

    limit: LimitKind
    """
    Which limit.
    """


class Line(BaseModel):
    """
    One line of `geometry.json.zst`, in reading order.
    """

    b: Annotated[list[float], Field(max_length=4, min_length=4)]
    """
    The box around the words.
    """
    t: str
    """
    The words joined by single spaces.
    """
    words: list[Word]
    """
    The words.
    """


class Refusal(BaseModel):
    """
    Exit code 3.
    """

    refused: RefusalCode
    """
    Why.
    """


class GeometryPage(BaseModel):
    """
    One page of `geometry.json.zst`.
    """

    h_pt: float
    """
    Height as displayed, in points.
    """
    lines: list[Line]
    """
    The lines.
    """
    n: Annotated[int, Field(ge=0)]
    """
    Page number, from 1.
    """
    rotation: Annotated[int, Field(ge=0, le=65535)]
    """
    Stored rotation in degrees clockwise.
    """
    w_pt: float
    """
    Width as displayed, in points.
    """


class Geometry(BaseModel):
    """
    The content of `geometry.json.zst`: zstd-compressed JSON.
    """

    pages: list[GeometryPage]
    """
    The pages in order.
    """


class EngineContract(BaseModel):
    """
    One property per document, so that one schema file holds every type.
    """

    analyze: AnalyzeOutput
    """
    `analyze`.
    """
    geometry: Geometry
    """
    `geometry.json.zst`.
    """
    limit_hit: LimitHit
    """
    Exit code 4.
    """
    mail: MailOutput
    """
    `mail`.
    """
    refusal: Refusal
    """
    Exit code 3.
    """
    scan: ScanEntry
    """
    One line of `scan`.
    """
    sheet: SheetOutput
    """
    `sheet`.
    """
    sheet_grid: SheetGrid
    """
    `sheet.json`.
    """
    store: StoreOutput
    """
    `store`.
    """
    verify: VerifyOutput
    """
    `verify`.
    """
    version: VersionOutput
    """
    `version`.
    """
