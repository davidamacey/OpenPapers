"""The words of a few pages, from the passages search reads: for somebody, or a program, that
wants more of a document than a snippet."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import Row

from ..errors import bad_request
from ..repos import pages
from ..schemas.documents import PageText, PageTextItem, PageTextQuery
from .context import Context
from .documents import readable_content

MAX_PAGES = 3
MAX_CHARS = 12_000
# More passages than three dense pages hold.
MAX_PASSAGES = 500


def _lines(rows: Sequence[Row[Any]], first: int, last: int) -> dict[int, list[str]]:
    """Each page's elements, with every heading where its section starts."""
    found: dict[int, list[str]] = {}
    above: set[str] = set()
    for row in rows:
        if not row.elements:
            continue
        headings = [part for part in row.heading.split(" > ") if part]
        start = row.elements[0]["page"]
        for heading in headings:
            if heading not in above and first <= start <= last:
                found.setdefault(start, []).append(heading)
        # The title is a passage of its own: the headings under it do not say it again.
        said = [e["text"] for e in row.elements] if row.kind == "title" else headings
        above = set(said)
        for element in row.elements:
            if first <= element["page"] <= last and element["text"]:
                found.setdefault(element["page"], []).append(element["text"])
    return found


async def page_text(ctx: Context, public_id: UUID, query: PageTextQuery) -> PageText:
    """The pages in order, cut at ``MAX_CHARS`` characters in all.

    Raises:
        PapersError: 400 for more than ``MAX_PAGES`` pages or a backward range; 404 outside the
            person's access, or when a program may not have the document's words.
    """
    last = query.first if query.last is None else query.last
    if not query.first <= last < query.first + MAX_PAGES:
        raise bad_request(f"Ask for 1 to {MAX_PAGES} pages.")
    row = await readable_content(ctx.db, ctx.actor, public_id)
    span = range(query.first, last + 1)
    rows = await pages.words(ctx.db, row.current_blob_id, row.recipe, span, MAX_PASSAGES)
    await ctx.db.commit()
    items = []
    left = MAX_CHARS
    for page_no, lines in sorted(_lines(rows, query.first, last).items()):
        text = "\n".join(lines)[:left]
        if not text:
            break
        items.append(PageTextItem(page_no=page_no, text=text))
        left -= len(text)
    return PageText(items=items)
