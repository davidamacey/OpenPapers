"""Search by meaning: the model is loaded once at start, and a missing one leaves the words."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from search_fakes import FakeRepo, candidate, element

from openpapers.clients import backends
from openpapers.routes.search import search_repo
from openpapers.services.search import QUERY_PREFIX
from openpapers.settings import Settings


class Model:
    model_name = "model"
    revision = "1"
    loaded: ClassVar[list[Model]] = []

    def __init__(self, settings: Settings) -> None:
        self.asked: list[str] = []
        Model.loaded.append(self)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.asked += texts
        return [[0.5, 0.25] for _ in texts]


def _search(harness: Harness, repo: FakeRepo, times: int = 1) -> list[int]:
    harness.person("ann")
    harness.app.dependency_overrides[search_repo] = lambda: repo
    with TestClient(harness.app) as client:
        headers = harness.sign_in(client, "ann")
        found = []
        for n in range(times):
            answer = client.get("/v1/search", params={"q": f"boiler{n}"}, headers=headers)
            assert answer.status_code == 200, answer.text
            found.append(len(answer.json()["hits"]))
    return found


def test_the_model_is_loaded_once_and_finds_by_meaning(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    Model.loaded = []
    monkeypatch.setattr(backends, "FastEmbedder", Model)
    repo = FakeRepo(nearest=[candidate(1)], elements={1: [element("Serviced.")]})

    assert _search(harness, repo, times=2) == [1, 1]
    [model] = Model.loaded
    assert model.asked == [QUERY_PREFIX + "boiler0", QUERY_PREFIX + "boiler1"]


def test_without_a_model_search_is_by_words_and_says_so_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    harness = Harness(tmp_path)
    repo = FakeRepo(
        lexical=[candidate(1)], nearest=[candidate(2)], elements={1: [element("Serviced.")]}
    )

    with caplog.at_level(logging.WARNING, logger="openpapers"):
        assert _search(harness, repo, times=2) == [1, 1]

    [warning] = [r.getMessage() for r in caplog.records if "words" in r.getMessage()]
    assert str(tmp_path) not in warning
    assert repo.detail_pairs == [(1, 1), (1, 1)]
