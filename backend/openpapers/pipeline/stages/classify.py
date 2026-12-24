"""``classify``: the document's date, its tags by the rules, and the contents it resembles."""

from __future__ import annotations

from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime

import pikepdf
from pikepdf.models.metadata import decode_pdf_date

from ...repos.duplicates import Pair, Wanted
from ...services.classify import date_from_lines, matching_tags, plausible
from ...services.similarity import PHASH_CANDIDATE_BITS, Side, compare, identifier_words
from .. import codec
from ..catalogue import Holder
from ..context import Context
from ..geometry import Geometry
from ..rows import BlobFacts
from .analyze import read_mail

# How many other contents one is compared with, by each way of finding them.
CANDIDATES = 25


def _written_date(context: Context, blob: BlobFacts, today: date) -> date | None:
    """The first date in the top third of page 1."""
    geometry = context.paths.geometry(blob.hex, blob.recipe)
    if not geometry.exists():
        return None
    pages = Geometry.model_validate_json(codec.decompress(geometry.read_bytes())).pages
    first = next((page for page in pages if page.n == 1), None)
    return date_from_lines(first.lines, context.date_order, today) if first else None


def _mail_date(context: Context, blob: BlobFacts) -> date | None:
    saved = read_mail(context, blob)
    header = saved.headers.get("date") if saved else None
    if not isinstance(header, str):
        return None
    try:
        return parsedate_to_datetime(header).date()
    except ValueError:
        return None


def _pdf_date(context: Context, blob: BlobFacts) -> date | None:
    """A PDF's own creation date. A converted view's would be the day it was converted."""
    try:
        with pikepdf.open(context.paths.blob(blob.hex)) as pdf:
            made = str(pdf.docinfo.get("/CreationDate", ""))
        return decode_pdf_date(made).date() if made else None
    except (pikepdf.PdfError, OSError, ValueError):
        return None


def _file_date(context: Context, blob: BlobFacts, holder: Holder) -> date | None:
    """What the file says of itself, else when the library file was last written."""
    if blob.kind == "email":
        found = _mail_date(context, blob)
    elif blob.kind == "pdf":
        found = _pdf_date(context, blob)
    else:
        found = None
    if found is None and holder.file_time is not None:
        found = holder.file_time.date()
    return found


def _pair(blob_id: int, other: int, kind: str, score: float) -> Pair:
    return Pair(min(blob_id, other), max(blob_id, other), kind, score)


def run(context: Context, blob: BlobFacts) -> None:
    catalogue = context.catalogue
    holders = catalogue.holders(blob.id)
    text = catalogue.text(blob.id)
    today = datetime.now(UTC).date()
    written = _written_date(context, blob, today)
    rules = catalogue.rules()
    day = None
    for holder in holders:
        found = written or _file_date(context, blob, holder)
        if found is not None and plausible(found, today):
            catalogue.set_date(holder.id, found)
        day = day or holder.doc_date or found
        for tag_id in sorted(matching_tags(rules.rules, f"{holder.title}\n{text}")):
            catalogue.tag(holder.id, tag_id, attachments=tag_id in rules.sensitive)
    phash = next((page.phash for page in context.records.pages(blob.id) if page.page_no == 1), None)
    mine = Side(phash, text, day)
    pairs = []
    wanted = Wanted(phash, PHASH_CANDIDATE_BITS, identifier_words(text), CANDIDATES)
    for other in catalogue.candidates(blob.id, wanted):
        found_pair = compare(mine, Side(other.phash, other.text, other.day))
        if found_pair is not None:
            pairs.append(_pair(blob.id, other.blob_id, *found_pair))
    catalogue.replace_pairs(blob.id, pairs)
