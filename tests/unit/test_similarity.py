"""Near-duplicates, new versions and collisions (B8)."""

from __future__ import annotations

from datetime import date

import pytest

from openpapers.services.similarity import Side, compare, hamming, identifiers

CLAUSES = " ".join(
    f"Clause {n}: the insurer covers item {n} of the schedule subject to the general terms."
    for n in range(1, 30)
)


def policy(year: int, premium: str, number: str = "POL-4471902") -> str:
    return (
        f"Car insurance {year}. Policy number {number}. Annual premium {premium} for {year}. "
        + CLAUSES
    )


def side(text: str, day: date | None = None, phash: int | None = 0x0F0F) -> Side:
    return Side(phash=phash, text=text, day=day)


def test_hamming_distance_of_signed_hashes() -> None:
    assert hamming(0b1011, 0b0010) == 2
    assert hamming(-1, 0) == 64


def test_a_scan_of_the_same_page_is_a_duplicate() -> None:
    a = side(policy(2025, "400.00"), date(2025, 1, 3), phash=0x0F0F)
    b = side(policy(2025, "400.00"), date(2025, 1, 3), phash=0x0F0E)

    found = compare(a, b)

    assert found is not None
    assert found[0] == "duplicate"
    assert found[1] == pytest.approx(1.0)


def test_pages_without_text_are_judged_by_their_picture() -> None:
    assert compare(side("", phash=0x0F0F), side("", phash=0x0F0E)) is not None
    assert compare(side("", phash=0x0F0F), side("", phash=-1)) is None


def test_the_same_policy_a_year_later_is_a_version() -> None:
    found = compare(
        side(policy(2025, "400.00"), date(2025, 1, 3)),
        side(policy(2026, "431.50"), date(2026, 1, 4)),
    )

    assert found is not None
    assert found[0] == "version"
    assert 0.6 <= found[1] < 1


def test_another_policy_on_the_same_form_is_only_related() -> None:
    found = compare(side(policy(2025, "400.00")), side(policy(2025, "400.00", "POL-9999111")))

    assert found is not None
    assert found[0] == "related"


def test_a_hash_collision_between_unrelated_pages_is_nothing() -> None:
    other = "Minutes of the allotment society meeting about water butts and the shed roof. " * 5

    assert compare(side(policy(2025, "400.00")), side(other)) is None


def test_identifiers_are_policy_numbers_not_dates_or_words() -> None:
    text = "Ref AB-123456 dated 2025-01-03 account 00998877 hello 12"

    assert identifiers(text) == {"AB123456", "00998877"}
