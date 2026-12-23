"""Where things are in the content store (plan section 8)."""

from __future__ import annotations

import logging
import os
import shutil
import time
from contextlib import suppress
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from ..clients.errors import Permanent
from ..services.files import blob_path, derived_dir

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class StorePaths:
    """Paths under ``OPENPAPERS_STORE_DIR``."""

    root: Path

    def staging(self, name: str) -> Path:
        """An upload in flight. The name is a bare file name, never a path."""
        if name in ("", ".", "..") or Path(name).name != name:
            raise Permanent("bad_staging_name")
        return self.root / "staging" / name

    def old_uploads(self, age: timedelta, limit: int, pattern: str = "*.part") -> list[Path]:
        """Staging files that nothing has written to for ``age``, the oldest first: uploads
        (``*.part``), or with ``pattern`` the ones set aside (``*.failed``)."""
        before = time.time() - age.total_seconds()
        found: list[tuple[float, Path]] = []
        for path in (self.root / "staging").glob(pattern):
            with suppress(FileNotFoundError):
                changed = path.stat().st_mtime
                if changed < before:
                    found.append((changed, path))
        return [path for _, path in sorted(found)[:limit]]

    def blob(self, sha256: str) -> Path:
        return blob_path(self.root, bytes.fromhex(sha256))

    def derived(self, sha256: str, recipe: int) -> Path:
        return derived_dir(self.root, bytes.fromhex(sha256), recipe)

    def remove_content(self, sha256: bytes) -> None:
        """What the store holds of a content nothing uses: everything made from it, and its blob
        when that is a link to a file of a library. A link is removed and never followed, so
        nothing under a library changes; a stored original stays (``remove_original``)."""
        original = blob_path(self.root, sha256)
        if original.is_symlink():
            original.unlink(missing_ok=True)
        # rmtree removes the links inside a tree without following them.
        with suppress(FileNotFoundError):
            shutil.rmtree(self.root / "derived" / sha256.hex())

    def remove_original(self, sha256: bytes) -> None:
        """The stored copy of a content, for a household that deletes originals. A link is not a
        copy: whatever it names stays, and so does the link. One that cannot be deleted is left
        behind and logged, so the others still go."""
        original = blob_path(self.root, sha256)
        if original.is_symlink():
            return
        try:
            original.unlink(missing_ok=True)
        except OSError as error:
            # The type alone: the message names the file.
            log.warning("a stored original could not be deleted: %s", type(error).__name__)

    def view(self, sha256: str, recipe: int) -> Path:
        return self.derived(sha256, recipe) / "view.pdf"

    def view_or_original(self, sha256: str, recipe: int) -> Path:
        """The view PDF; a PDF with text is its own."""
        view = self.view(sha256, recipe)
        return view if view.exists() else self.blob(sha256)

    def geometry(self, sha256: str, recipe: int) -> Path:
        return self.derived(sha256, recipe) / "geometry.json.zst"

    def docling(self, sha256: str, recipe: int) -> Path:
        return self.derived(sha256, recipe) / "docling.json.zst"

    def inside(self, path: str) -> Path:
        """A path another program named, which must lie in the store."""
        found = (self.root / path).resolve()
        if not found.is_relative_to(self.root.resolve()):
            raise Permanent("outside_store")
        return found


def write_atomic(target: Path, data: bytes) -> None:
    """Readers see the old file or the whole new one."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f"{target.name}.part")
    try:
        part.write_bytes(data)
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)
