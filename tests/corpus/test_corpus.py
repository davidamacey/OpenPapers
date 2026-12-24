"""The GovDocs1 sample through a running stack: each file ends ready or with a typed refusal.

Run by ``scripts/corpus_e2e.sh``. The wire fields are those of docs/design/00_plan.md section 14;
they move with the contract when the upload and document routes are built.
"""

from __future__ import annotations

import os
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
import pytest

from scripts import corpus_manifest

pytestmark = pytest.mark.corpus

POLL_S = 2.0
FILE_TIMEOUT_S = 900.0


def required(name: str) -> str:
    value = os.environ.get(name)
    assert value, f"{name} is not set: run scripts/corpus_e2e.sh"
    return value


def outcome(client: httpx.Client, path: Path) -> str:
    """Upload one file and wait for its end: ``ready``, ``duplicate`` or a refusal's code."""
    with path.open("rb") as handle:
        answer = client.post(
            "/v1/uploads",
            files={"file": (path.name, handle)},
            # The demo shares them with its household (scripts/demo.sh load).
            params={"visibility": os.environ.get("OPENPAPERS_CORPUS_VISIBILITY", "private")},
        )
    if answer.status_code == httpx.codes.CONFLICT:
        return "duplicate"
    if answer.status_code != httpx.codes.ACCEPTED:
        code = answer.json().get("code")
        assert answer.status_code < 500, f"{path.name}: {answer.status_code} {code}"
        assert code, f"{path.name}: refused with no code"
        return str(code)
    document = answer.json()["document"]["id"]
    deadline = time.monotonic() + FILE_TIMEOUT_S
    while time.monotonic() < deadline:
        state = client.get(f"/v1/documents/{document}").raise_for_status().json()
        if state["state"] == "ready":
            return "ready"
        if state["state"] == "failed":
            assert state.get("error_code"), f"{path.name}: failed with no code"
            return str(state["error_code"])
        time.sleep(POLL_S)
    pytest.fail(f"{path.name}: not finished after {FILE_TIMEOUT_S:.0f} s")


def test_every_listed_file_ends_ready_or_refused() -> None:
    files = corpus_manifest.files("corpus", corpus_manifest.corpus_dir())
    url = os.environ.get("OPENPAPERS_CORPUS_API_URL", "http://127.0.0.1:5874")
    headers = {"authorization": f"Bearer {required('OPENPAPERS_CORPUS_TOKEN')}"}

    with httpx.Client(base_url=url, headers=headers, timeout=120) as client:
        outcomes = Counter(outcome(client, path) for path in files)

    sys.stdout.write(f"\ncorpus outcomes: {dict(outcomes)}\n")
    assert sum(outcomes.values()) == len(files)
    assert outcomes["ready"] > 0
