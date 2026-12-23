"""The parity guard reads test sources only, so a changed binary test document does not stop it."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import ROOT

GUARD = ROOT / "scripts/guards/check_parity_ledger.py"
TEST = "tests/unit/test_one.py"
DOCUMENT = "tests/fixtures/scan.pdf"


@pytest.mark.parametrize(
    ("source", "code"),
    [("def test_a() -> None: ...\n", 0), ("", 1)],
    ids=["kept", "removed"],
)
def test_a_changed_binary_document_does_not_stop_the_guard(
    tmp_path: Path, source: str, code: int
) -> None:
    # A hook that runs the tests exports GIT_DIR and friends: they would point at this repository.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}

    def git(*args: str) -> None:
        identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", *identity, *args], cwd=tmp_path, env=env, check=True)

    def write(test: str, document: bytes) -> None:
        (tmp_path / TEST).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / DOCUMENT).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / TEST).write_text(test, encoding="utf-8")
        (tmp_path / DOCUMENT).write_bytes(document)
        git("add", ".")

    git("init", "-q")
    write("def test_a() -> None: ...\n", b"%PDF\n\x93\x8c")
    git("commit", "-q", "--no-gpg-sign", "-m", "test: one")
    write(source + "\n", b"%PDF\n\x93\x8d")

    done = subprocess.run(
        [sys.executable, "-B", str(GUARD)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert done.returncode == code, done.stderr
    assert (f"{TEST}::test_a" in done.stderr) == (code == 1)
