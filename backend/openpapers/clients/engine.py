"""The ``papers-engine`` CLI (plan section 11.2): one JSON document on stdout, typed exit codes.

The answers are read with the models generated from the engine's JSON Schemas
(``engine_models``). The engine takes its limits from the environment; it also reads
``PAPERS_PDFIUM_DIR``, which it inherits from this process.
"""

from __future__ import annotations

import json
import math
from collections.abc import Collection
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .engine_models import AnalyzeOutput, MailOutput, ScanEntry, SheetOutput, StoreOutput
from .errors import Permanent, Transient
from .process import run_bounded

# The contract's exit codes (0 ok, 2 bad arguments, 3 refused, 4 limit, 5 internal), and the
# shell's 127 from prlimit when there is no such program.
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_REFUSED = 3
EXIT_LIMIT = 4
EXIT_NOT_FOUND = 127


# The first scan of a large folder reads every file in it.
SCAN_TIMEOUT_S = 6 * 3600

Result = TypeVar("Result", bound=BaseModel)


def _refusal(stdout: bytes) -> str:
    try:
        code = json.loads(stdout)["refused"]
    except (ValueError, KeyError, TypeError):
        return "refused"
    return code if isinstance(code, str) and code.isidentifier() else "refused"


@dataclass(frozen=True)
class Limits:
    """What one call may take (plan section 10.2)."""

    timeout_s: float
    memory_mb: int
    max_pages: int
    max_upload_mb: int

    def environment(self) -> dict[str, str]:
        """As the engine reads them: positive whole numbers."""
        return {
            "OPENPAPERS_MAX_PAGES": str(self.max_pages),
            "OPENPAPERS_MAX_UPLOAD_MB": str(self.max_upload_mb),
            "OPENPAPERS_ENGINE_TIMEOUT_S": str(max(1, math.ceil(self.timeout_s))),
            "OPENPAPERS_ENGINE_MEMORY_MB": str(self.memory_mb),
        }


class EngineClient:
    """One subprocess per call, under the time and memory limits of plan section 10.2."""

    def __init__(self, store_dir: Path, limits: Limits, *, binary: str = "papers-engine") -> None:
        self._store = store_dir
        self._limits = limits
        self._binary = binary

    def _call(self, model: type[Result], command: str, *args: str) -> Result:
        stdout = self._run(command, *args, timeout_s=self._limits.timeout_s)
        try:
            return model.model_validate_json(stdout)
        except ValidationError:
            raise Permanent("engine_output") from None

    def _run(self, command: str, *args: str, timeout_s: float) -> bytes:
        finished = run_bounded(
            [self._binary, command, "--store", str(self._store), *args],
            timeout_s=timeout_s,
            memory_mb=self._limits.memory_mb,
            env=replace(self._limits, timeout_s=timeout_s).environment(),
        )
        if finished.timed_out:
            raise Permanent("engine_timeout")
        code = finished.returncode
        if code == EXIT_OK:
            return finished.stdout
        if code == EXIT_USAGE:
            raise Permanent("engine_usage")
        if code == EXIT_REFUSED:
            raise Permanent(_refusal(finished.stdout))
        if code == EXIT_NOT_FOUND:
            raise Permanent("engine_missing")
        if code == EXIT_LIMIT or code < 0:
            # A signal is the memory limit (an allocation that fails under it aborts) or the
            # kernel's out-of-memory killer.
            raise Permanent("engine_limit")
        raise Transient("engine_internal")

    def store(self, path: Path) -> StoreOutput:
        """Place a copy of a file in the content store (a no-op when its bytes are there)."""
        return self._call(StoreOutput, "store", "--input", str(path))

    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeOutput:
        """Pages, text geometry, page images and thumbnails of a blob or of its view PDF."""
        view = ("--source", "view") if source_view else ()
        return self._call(
            AnalyzeOutput, "analyze", "--sha256", sha256, "--recipe", str(recipe), *view
        )

    def sheet(self, sha256: str, recipe: int) -> SheetOutput:
        """The grid of a spreadsheet blob, written as ``sheet.json``."""
        return self._call(SheetOutput, "sheet", "--sha256", sha256, "--recipe", str(recipe))

    def scan(self, root: Path, manifest: Path, include: Collection[str]) -> list[ScanEntry]:
        """The files below ``root`` with these extensions, compared with the manifest (NDJSON,
        plan section 11.2). Files of other types are neither read nor listed."""
        if not include:
            return []
        stdout = self._run(
            "scan",
            "--root",
            str(root),
            "--manifest",
            str(manifest),
            "--include",
            ",".join(sorted(include)),
            timeout_s=SCAN_TIMEOUT_S,
        )
        try:
            return [ScanEntry.model_validate_json(line) for line in stdout.splitlines() if line]
        except ValidationError:
            raise Permanent("engine_output") from None

    def mail(self, sha256: str) -> MailOutput:
        """Headers, body and attachments of a stored e-mail."""
        return self._call(MailOutput, "mail", "--sha256", sha256)
