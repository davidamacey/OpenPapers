"""Reading ``tests/corpus/govdocs1.tsv``, the list of GovDocs1 files the tests and scripts use.

The corpus is public-domain test data kept outside the repository. A missing folder or a file whose
checksum differs is an error: a run that skipped it would look green.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tests/corpus/govdocs1.tsv"
DEFAULT_CORPUS = Path("/mnt/nas/ai/datasets/documents/govdocs1")


class CorpusError(Exception):
    """The corpus is missing or not the files the manifest names."""


@dataclass(frozen=True)
class Entry:
    """One listed file."""

    path: str
    sha256: str
    sets: frozenset[str]


def entries(manifest: Path = MANIFEST) -> list[Entry]:
    """Every row of the manifest."""
    rows = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        path, sha256, sets = line.split("\t")
        rows.append(Entry(path, sha256, frozenset(sets.split(","))))
    return rows


def corpus_dir() -> Path:
    """``OPENPAPERS_CORPUS_DIR`` or the default folder."""
    return Path(os.environ.get("OPENPAPERS_CORPUS_DIR") or DEFAULT_CORPUS)


def files(name: str, corpus: Path, manifest: Path = MANIFEST) -> list[Path]:
    """The files of one set, each checked against its checksum.

    Raises:
        CorpusError: the set is empty, or a file is missing or differs.
    """
    chosen = [entry for entry in entries(manifest) if name in entry.sets]
    if not chosen:
        raise CorpusError(f"no file of set {name!r} is listed in {manifest.name}")
    found = []
    for entry in chosen:
        path = corpus / entry.path
        if not path.is_file():
            raise CorpusError(f"{entry.path} is not in the corpus folder {corpus}")
        with path.open("rb") as handle:
            if hashlib.file_digest(handle, "sha256").hexdigest() != entry.sha256:
                raise CorpusError(f"{entry.path} differs from the listed checksum")
        found.append(path)
    return found
