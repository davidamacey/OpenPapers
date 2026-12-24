"""The five match algorithms and the date rule (plan 10.1), on fixtures."""

from __future__ import annotations

from datetime import date

import pytest

from openpapers.pipeline.geometry import Line
from openpapers.services.classify import Rule, date_from_lines, matches, matching_tags

TEXT = (
    "Acme Insurance\nCar insurance policy\nPolicy number POL-4471902\n"
    "The premium is due on renewal. Vehicle: family estate."
)


@pytest.mark.parametrize(
    ("algorithm", "match", "found"),
    [
        ("any", "boat Premium", True),
        ("any", "boat caravan", False),
        ("any", '"car insurance" boat', True),
        ("any", "insur", False),  # whole words only
        ("all", "premium VEHICLE", True),
        ("all", "premium boat", False),
        ("all", '"car   insurance" policy', True),
        ("exact", "car insurance policy", True),
        ("exact", "policy insurance", False),
        ("regex", r"POL-\d{7}", True),
        ("regex", r"POL-\d{9}", False),
        ("fuzzy", "car insurence policy", True),
        ("fuzzy", "boat mooring licence", False),
    ],
)
def test_the_five_algorithms(algorithm: str, match: str, found: bool) -> None:
    assert matches(algorithm, match, TEXT) is found


@pytest.mark.parametrize("algorithm", ["any", "all", "exact", "regex", "fuzzy"])
def test_an_empty_rule_matches_nothing(algorithm: str) -> None:
    assert matches(algorithm, "   ", TEXT) is False


def test_a_text_shorter_than_a_fuzzy_rule_does_not_match() -> None:
    assert matches("fuzzy", "car insurance policy", "car") is False


def test_a_runaway_or_broken_regex_matches_nothing() -> None:
    assert matches("regex", r"(a|aa)+$", "a" * 5000 + "!") is False
    assert matches("regex", "(", TEXT) is False


def test_the_tags_of_the_rules_that_match() -> None:
    rules = [Rule("premium", "any", 3), Rule("boat", "any", 4), Rule("vehicle", "all", 5)]

    assert matching_tags(rules, TEXT) == {3, 5}


def _line(text: str, top: float, left: float = 0.1) -> Line:
    return Line(t=text, b=(left, top, left + 0.3, top + 0.02))


TODAY = date(2026, 6, 1)


def test_the_first_date_in_the_top_third_wins() -> None:
    lines = [
        _line("Paid on 2 May 2025", 0.6),
        _line("Issued 14 March 2025, renews 1 April 2025", 0.2),
        _line("Ref 03/02/2025", 0.1, left=0.6),
    ]

    assert date_from_lines(lines, "MDY", TODAY) == date(2025, 3, 2)


@pytest.mark.parametrize(
    ("text", "order", "expected"),
    [
        ("Date: 2025-04-09", "DMY", date(2025, 4, 9)),
        ("Date: 04/09/2025", "MDY", date(2025, 4, 9)),
        ("Date: 04/09/2025", "DMY", date(2025, 9, 4)),
        ("Date: March 5th, 2024", "MDY", date(2024, 3, 5)),
        ("Date: 5 Mar 2024", "MDY", date(2024, 3, 5)),
        ("Born 1 May 1812", "MDY", None),
        ("Valid until 1 May 2031", "MDY", None),
        ("Page 3 of 12, March", "MDY", None),
        ("Impossible 31/02/2025", "DMY", None),
    ],
)
def test_what_counts_as_a_date(text: str, order: str, expected: date | None) -> None:
    assert date_from_lines([_line(text, 0.1)], order, TODAY) == expected


def test_no_date_below_the_top_third() -> None:
    assert date_from_lines([_line("2 May 2025", 0.5)], "MDY", TODAY) is None
