"""Each backend factory returns what its setting names (plan 01, section 4.4)."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import pytest

from openpapers import ocr_plugin
from openpapers.clients import backends
from openpapers.pipeline import embedder
from openpapers.settings import Settings


def _settings(tmp_path: Path, **values: object) -> Settings:
    return Settings.model_validate({"store_dir": tmp_path, **values})


def test_each_backend_factory_returns_the_settings_choice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[Settings] = []

    def fake_embedder(settings: Settings) -> str:
        built.append(settings)
        return "fe"

    monkeypatch.setattr(backends, "FastEmbedder", fake_embedder)
    default = _settings(tmp_path)

    assert backends.ocr_backend(default) is ocr_plugin.run_ocr
    chosen = _settings(tmp_path, ocr_engine="openprocessor")
    assert backends.ocr_backend(chosen) is ocr_plugin.run_openprocessor_ocr
    assert cast("object", backends.embedder(default)) == "fe"
    assert built == [default]
    assert backends.reranker(default) is None
    assert backends.local_llm(default) is None
    llm = _settings(tmp_path, local_llm_url="http://llm/v1", local_llm_model="m")
    assert backends.local_llm(llm) == backends.LocalLlmEndpoint("http://llm/v1", "m")
    assert default.facts_llm is False
    assert backends.Embedder is embedder.Embedder


@pytest.mark.parametrize(
    ("factory", "setting", "value"),
    [
        ("embedder", "embed_backend", "http"),
        ("reranker", "rerank_backend", "fastembed"),
        ("reranker", "rerank_backend", "http"),
    ],
)
def test_a_backend_that_is_not_built_yet_is_refused_by_name(
    tmp_path: Path, factory: str, setting: str, value: str
) -> None:
    with pytest.raises(backends.BackendNotBuilt, match=setting.upper()):
        getattr(backends, factory)(_settings(tmp_path, **{setting: value}))


def test_a_local_model_needs_a_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="LOCAL_LLM_MODEL"):
        backends.local_llm(_settings(tmp_path, local_llm_url="http://llm/v1"))
