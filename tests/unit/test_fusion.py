"""Reciprocal rank fusion of the two candidate lists."""

from __future__ import annotations

import pytest
from search_fakes import candidate

from openpapers.services.search import fuse
from scripts.bench_search import score_ranks


def test_a_chunk_in_both_lists_adds_both_reciprocal_ranks() -> None:
    fused = fuse([candidate(1), candidate(2)], [candidate(2)], k=60)

    scores = {found.candidate.chunk_id: found.score for found in fused}

    assert scores == {1: pytest.approx(1 / 61), 2: pytest.approx(1 / 62 + 1 / 61)}
    assert [found.candidate.chunk_id for found in fused] == [2, 1]


def test_the_same_chunk_in_two_documents_is_two_entries() -> None:
    fused = fuse([candidate(1, document=1), candidate(1, document=2)], [], k=60)

    assert len(fused) == 2


def test_the_relevance_scores_of_ranks() -> None:
    scored = score_ranks([1, 2, 7, None])

    assert (scored.recall_5, scored.recall_10) == (0.5, 0.75)
    assert scored.mrr == pytest.approx((1 + 1 / 2 + 1 / 7) / 4)
