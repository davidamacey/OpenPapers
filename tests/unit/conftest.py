"""Shared fixtures of the offline tests."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from api_harness import Harness, started
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """No setting of the developer's shell reaches a test."""
    for name in [name for name in os.environ if name.startswith("OPENPAPERS_")]:
        monkeypatch.delenv(name)


@pytest.fixture
def harness(tmp_path: Path) -> Harness:
    """The API on SQLite, with a temporary store."""
    return Harness(tmp_path, max_upload_mb=1)


@pytest.fixture
def client(harness: Harness) -> Iterator[TestClient]:
    yield from started(harness)
