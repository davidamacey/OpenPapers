"""The corpus list is well formed, and a missing or changed file is an error, never a skip."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts import corpus_manifest
from scripts.corpus_manifest import CorpusError


def manifest(tmp_path: Path, content: bytes) -> Path:
    listed = tmp_path / "list.tsv"
    digest = hashlib.sha256(content).hexdigest()
    listed.write_text(f"# a comment\nfiles/a.pdf\t{digest}\tcorpus,spike\n", encoding="utf-8")
    return listed


def test_the_committed_list_names_each_file_once_with_a_checksum() -> None:
    rows = corpus_manifest.entries()

    assert len({row.path for row in rows}) == len(rows) == 200
    assert all(len(row.sha256) == 64 and "corpus" in row.sets for row in rows)
    assert sum("e2e" in row.sets for row in rows) == 20
    assert all(not Path(row.path).is_absolute() and ".." not in row.path for row in rows)


def test_a_listed_file_that_matches_is_returned(tmp_path: Path) -> None:
    (tmp_path / "files").mkdir()
    (tmp_path / "files/a.pdf").write_bytes(b"one")

    found = corpus_manifest.files("spike", tmp_path, manifest(tmp_path, b"one"))

    assert found == [tmp_path / "files/a.pdf"]


@pytest.mark.parametrize(
    ("name", "on_disk", "message"),
    [
        ("spike", None, "is not in the corpus folder"),
        ("spike", b"two", "differs from the listed checksum"),
        ("scan", b"one", "no file of set"),
    ],
)
def test_anything_else_is_an_error(
    tmp_path: Path, name: str, on_disk: bytes | None, message: str
) -> None:
    if on_disk is not None:
        (tmp_path / "files").mkdir()
        (tmp_path / "files/a.pdf").write_bytes(on_disk)

    with pytest.raises(CorpusError, match=message):
        corpus_manifest.files(name, tmp_path, manifest(tmp_path, b"one"))
