"""The ``papers-engine`` CLI (plan section 11.2): one JSON document on stdout, typed exit codes.

The output models here are a minimal typed reading of the contract. They are replaced by the
models generated from the engine's JSON Schemas (``clients/engine_models.py``, lane E).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, Field, ValidationError

from .errors import Permanent, Transient
from .process import run_bounded

# The contract's exit codes (0 ok, 2 bad arguments, 3 refused, 4 limit, 5 internal), and the
# shell's 127 from prlimit when there is no such program.
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_REFUSED = 3
EXIT_LIMIT = 4
EXIT_NOT_FOUND = 127


class StoreResult(BaseModel):
    """``store``."""

    sha256: str
    size: int
    mime: str
    kind: str
    existed: bool


class EnginePage(BaseModel):
    """One page of ``analyze``."""

    n: int
    w_pt: float
    h_pt: float
    rotation: int = 0
    has_text: bool
    chars: int = 0


class AnalyzeResult(BaseModel):
    """``analyze``."""

    pages: list[EnginePage] = Field(default_factory=list)
    derived: list[str] = Field(default_factory=list)
    phash: int | None = None


class ScanEntry(BaseModel):
    """One line of ``scan``. ``sha256`` is None for a removed or unreadable file."""

    rel_path: str
    size: int
    mtime: int
    sha256: str | None = None
    change: Literal["new", "modified", "unchanged", "removed"]


# The first scan of a large folder reads every file in it.
SCAN_TIMEOUT_S = 6 * 3600


class Attachment(BaseModel):
    """One attachment that ``mail`` placed in the store."""

    sha256: str
    filename: str
    mime: str


class MailResult(BaseModel):
    """``mail``."""

    headers: dict[str, Any] = Field(default_factory=dict)
    body_html_path: str | None = None
    attachments: list[Attachment] = Field(default_factory=list)


Result = TypeVar("Result", bound=BaseModel)


def _refusal(stdout: bytes) -> str:
    try:
        code = json.loads(stdout)["refused"]
    except (ValueError, KeyError, TypeError):
        return "refused"
    return code if isinstance(code, str) and code.isidentifier() else "refused"


class EngineClient:
    """One subprocess per call, under the time and memory limits of plan section 10.2."""

    def __init__(
        self,
        store_dir: Path,
        *,
        timeout_s: float,
        memory_mb: int,
        binary: str = "papers-engine",
    ) -> None:
        self._store = store_dir
        self._timeout_s = timeout_s
        self._memory_mb = memory_mb
        self._binary = binary

    def _call(self, model: type[Result], command: str, *args: str) -> Result:
        stdout = self._run(command, *args, timeout_s=self._timeout_s)
        try:
            return model.model_validate_json(stdout)
        except ValidationError:
            raise Permanent("engine_output") from None

    def _run(self, command: str, *args: str, timeout_s: float) -> bytes:
        finished = run_bounded(
            [self._binary, command, "--store", str(self._store), *args],
            timeout_s=timeout_s,
            memory_mb=self._memory_mb,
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
            # A signal is the memory limit or the kernel's out-of-memory killer.
            raise Permanent("engine_limit")
        raise Transient("engine_internal")

    def store(self, path: Path) -> StoreResult:
        """Place a file in the content store (a no-op when its bytes are there)."""
        return self._call(StoreResult, "store", "--input", str(path))

    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeResult:
        """Pages, text geometry, page images and thumbnails of a blob or of its view PDF."""
        view = ("--source", "view") if source_view else ()
        return self._call(
            AnalyzeResult, "analyze", "--sha256", sha256, "--recipe", str(recipe), *view
        )

    def scan(self, root: Path, manifest: Path) -> list[ScanEntry]:
        """Every file below ``root`` compared with the manifest (NDJSON, plan section 11.2)."""
        stdout = self._run(
            "scan", "--root", str(root), "--manifest", str(manifest), timeout_s=SCAN_TIMEOUT_S
        )
        try:
            return [ScanEntry.model_validate_json(line) for line in stdout.splitlines() if line]
        except ValidationError:
            raise Permanent("engine_output") from None

    def mail(self, sha256: str) -> MailResult:
        """Headers, body and attachments of a stored e-mail."""
        return self._call(MailResult, "mail", "--sha256", sha256)
