"""What a document says about itself: its date, and which tag rules its words match. Pure.

The matching follows Paperless-ngx (GPL-3.0 behaviour, not code:
https://github.com/paperless-ngx/paperless-ngx/blob/main/src/documents/matching.py): whole words,
case-insensitive, quoted phrases kept together, and a fuzzy rule needs a partial ratio of 90.
Dates are found by pattern and read by dateparser
(https://dateparser.readthedocs.io/en/latest/settings.html).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import dateparser
import regex
from rapidfuzz import fuzz

from ..pipeline.geometry import Line

log = logging.getLogger(__name__)

# A rule is a person's own pattern: it may backtrack for ever.
REGEX_TIMEOUT_S = 0.5
MAX_TEXT_CHARS = 200_000
MAX_MATCH_CHARS = 200
FUZZY_SCORE = 90
TOP_OF_PAGE = 1 / 3
FIRST_YEAR = 1900
# Day, month and year, each written as a number.
_NUMERIC_PARTS = 3

_TERMS = regex.compile(r'"([^"]+)"|(\S+)')
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_DATES = regex.compile(
    r"\b(?:(?P<iso>\d{4}-\d{1,2}-\d{1,2})"
    r"|\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d{2})"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?[ -]{_MONTH}\.?,?[ -]\d{{4}}"
    rf"|{_MONTH}\.? \d{{1,2}}(?:st|nd|rd|th)?,? \d{{4}})\b",
    regex.IGNORECASE,
)


@dataclass(frozen=True)
class Rule:
    """An enabled tag rule."""

    match: str
    algorithm: str
    tag_id: int


def _terms(match: str) -> list[str]:
    """The words and quoted phrases of a rule, as patterns that let any white space in."""
    found = (quoted or word for quoted, word in _TERMS.findall(match))
    return [r"\s+".join(map(regex.escape, term.split())) for term in found if term.split()]


def _search(pattern: str, text: str) -> bool:
    return bool(regex.search(pattern, text, regex.IGNORECASE, timeout=REGEX_TIMEOUT_S))


def _word(term: str) -> str:
    return rf"(?<!\w){term}(?!\w)"


def _fuzzy(match: str, text: str) -> bool:
    wanted, held = (regex.sub(r"[^\w\s]", "", part).lower().strip() for part in (match, text))
    # ``partial_ratio`` swaps its sides when the text is the shorter one.
    if not wanted or len(held) < len(wanted):
        return False
    return fuzz.partial_ratio(wanted, held, score_cutoff=FUZZY_SCORE) > 0


def matches(algorithm: str, match: str, text: str) -> bool:
    """Whether a rule's words are in the text. A pattern that is broken or too slow is not."""
    text = text[:MAX_TEXT_CHARS]
    match = match.strip()
    if not match:
        return False
    try:
        if algorithm == "regex":
            return _search(match, text)
        if algorithm == "fuzzy":
            return _fuzzy(match, text)
        if algorithm == "exact":
            return _search(_word(r"\s+".join(map(regex.escape, match.split()))), text)
        every = algorithm == "all"
        found = (_search(_word(term), text) for term in _terms(match))
        return all(found) if every else any(found)
    except (TimeoutError, regex.error) as error:
        # The rule's words are the household's own: only the kind of failure is logged.
        log.warning("a tag rule was not applied: %s", type(error).__name__)
        return False


def matching_tags(rules: Sequence[Rule], text: str) -> set[int]:
    """The tags whose rules match."""
    return {rule.tag_id for rule in rules if matches(rule.algorithm, rule.match, text)}


def _read(found: regex.Match[str], order: str) -> date | None:
    if found["iso"]:
        # Read here: dateparser would apply DATE_ORDER to the month and day of an ISO date.
        year, month, day = map(int, found["iso"].split("-"))
        try:
            return date(year, month, day)
        except ValueError:
            return None
    read = dateparser.parse(
        found[0], languages=["en"], settings={"STRICT_PARSING": True, "DATE_ORDER": order}
    )
    if read is None:
        return None
    # dateparser reads an impossible 31/02 in the other order; a date it cannot keep is dropped.
    numbers = regex.findall(r"\d+", found[0])
    if len(numbers) == _NUMERIC_PARTS:
        first = 0 if order == "DMY" else 1
        if (read.day, read.month) != (int(numbers[first]), int(numbers[1 - first])):
            return None
    return read.date()


def plausible(day: date, today: date) -> bool:
    """A document is not from before 1900 or from the future (a renewal or expiry date)."""
    return day.year >= FIRST_YEAR and day <= today + timedelta(days=1)


def first_date(text: str, order: str, today: date) -> date | None:
    """The first plausible date written in the text."""
    for found in _DATES.finditer(text[:MAX_TEXT_CHARS]):
        day = _read(found, order)
        if day is not None and plausible(day, today):
            return day
    return None


def date_from_lines(lines: Sequence[Line], order: str, today: date) -> date | None:
    """The first date in the top third of a page, reading down and then across."""
    top = sorted((line for line in lines if line.b[1] < TOP_OF_PAGE), key=lambda x: x.b[1::-1])
    return first_date("\n".join(line.t for line in top), order, today)
