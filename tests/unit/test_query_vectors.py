"""The vector of a search: the model's query instruction, the cache, and a model that fails."""

from __future__ import annotations

from collections.abc import Sequence

from api_harness import FakeRedis

from openpapers.services.search import QUERY_PREFIX, QueryVectors


class Model:
    model_name = "model"
    revision = "1"

    def __init__(self, *, broken: bool = False) -> None:
        self.asked: list[str] = []
        self.broken = broken

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.asked += texts
        if self.broken:
            raise RuntimeError("no")
        return [[0.5, 0.25] for _ in texts]


async def test_a_query_is_embedded_once_with_the_models_instruction() -> None:
    model, redis = Model(), FakeRedis()
    vectors = QueryVectors(redis, model)

    assert await vectors.vector("boiler") == [0.5, 0.25]
    assert await vectors.vector("boiler") == [0.5, 0.25]
    assert model.asked == [QUERY_PREFIX + "boiler"]
    assert "boiler" not in "".join(redis.values)


async def test_a_model_that_fails_leaves_search_to_the_words() -> None:
    assert await QueryVectors(FakeRedis(), Model(broken=True)).vector("boiler") is None
