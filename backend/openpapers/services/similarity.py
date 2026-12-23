"""How alike two contents are: the same document, a newer version of one, or a relative (B8).

Pure. The text measure is the Jaccard similarity of word 5-shingles, computed here exactly. The
engine's 128-permutation ``minhash`` estimates the same number: when ``analyze`` emits it,
:func:`text_similarity` is the one function that changes (docs/design/01_beyond_the_others.md B8).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import regex

SHINGLE_WORDS = 5
# Differing bits of two 64-bit page hashes: how far apart candidates may be, and how close two
# pages without text must be to count as the same.
PHASH_CANDIDATE_BITS = 10
PHASH_SAME_BITS = 4
SAME_TEXT = 0.9
SIMILAR_TEXT = 0.6
MAX_IDENTIFIERS = 8
IDENTIFIER_DIGITS = 4
MAX_TEXT_CHARS = 100_000

_HASH_MASK = (1 << 64) - 1
_WORDS = regex.compile(r"\w+")
# A policy, account or reference number: at least six characters, four of them digits.
_IDENTIFIER = regex.compile(r"(?<![\w/.-])[A-Z0-9](?:[A-Z0-9/-]{4,30})[A-Z0-9](?![\w/-])")
_DATE_SHAPE = regex.compile(r"\d{4}-\d\d?-\d\d?|\d\d?[/-]\d\d?[/-]\d{2,4}")


@dataclass(frozen=True)
class Side:
    """One of the two contents: its first page's hash, its text and its date."""

    phash: int | None
    text: str
    day: date | None = None


def hamming(a: int, b: int) -> int:
    """How many of 64 bits differ; the hashes are stored signed."""
    return ((a ^ b) & _HASH_MASK).bit_count()


def shingles(text: str) -> set[tuple[str, ...]]:
    words = _WORDS.findall(text[:MAX_TEXT_CHARS].lower())
    if len(words) < SHINGLE_WORDS:
        return {tuple(words)} if words else set()
    return {tuple(words[i : i + SHINGLE_WORDS]) for i in range(len(words) - SHINGLE_WORDS + 1)}


def text_similarity(a: str, b: str) -> float:
    """0 to 1. The seam for the engine's ``minhash``."""
    first, second = shingles(a), shingles(b)
    if not first or not second:
        return 0.0
    return len(first & second) / len(first | second)


def identifier_words(text: str) -> list[str]:
    """Numbers that name a policy or account, as written, in the order met."""
    found = (m[0] for m in _IDENTIFIER.finditer(text[:MAX_TEXT_CHARS]))
    numbers = (
        word
        for word in found
        if sum(c.isdigit() for c in word) >= IDENTIFIER_DIGITS and not _DATE_SHAPE.fullmatch(word)
    )
    return list(dict.fromkeys(numbers))[:MAX_IDENTIFIERS]


def identifiers(text: str) -> set[str]:
    """The same numbers, comparable: without their separators."""
    return {word.replace("-", "").replace("/", "") for word in identifier_words(text)}


def compare(a: Side, b: Side) -> tuple[str, float] | None:
    """``(kind, score)``, or nothing: two pages that only look alike are not a pair."""
    near = None
    if a.phash is not None and b.phash is not None:
        near = hamming(a.phash, b.phash)
    if not a.text.strip() and not b.text.strip():
        if near is None or near > PHASH_SAME_BITS:
            return None
        return "duplicate", 1 - near / 64
    score = text_similarity(a.text, b.text)
    if score < SIMILAR_TEXT:
        return None
    first, second = identifiers(a.text), identifiers(b.text)
    shared = bool(first & second)
    dates_differ = a.day is not None and b.day is not None and a.day != b.day
    if shared and dates_differ:
        return "version", score
    # Two different numbers on one form are two documents, however alike the words are.
    if score >= SAME_TEXT and not dates_differ and (shared or not (first and second)):
        return "duplicate", score
    return "related", score
