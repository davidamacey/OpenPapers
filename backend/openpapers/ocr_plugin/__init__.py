"""OCR of scans with OCRmyPDF 17: its built-in Tesseract engine, or OpenProcessor.

OCRmyPDF runs as its own program (``python -m ocrmypdf``), as its documentation advises for
services (https://ocrmypdf.readthedocs.io/en/latest/api.html): a crash or a hang ends that process
alone. ``--mode skip`` leaves pages that already have text as they are. The OpenProcessor engine
is an OCRmyPDF plugin in this package (``openprocessor``); its line scores are kept next to the
view PDF.
"""

from __future__ import annotations

import json
import sys
import tempfile
from enum import IntEnum
from pathlib import Path

from ocrmypdf.exceptions import ExitCode

from ..clients.errors import Permanent, Transient, Waiting
from ..clients.process import run_bounded
from ..pipeline import codec
from ..pipeline.paths import write_atomic

PAGE_TIMEOUT_S = 60
# Starting up, rasterising and writing the PDF, on top of the pages.
BASE_TIMEOUT_S = 300
JOBS = 2
# Scans and photos often claim no resolution or a meaningless one; OCRmyPDF then refuses them.
IMAGE_DPI = 300
LANGUAGE = "eng"
PLUGIN = f"{__name__}.openprocessor"
# Each page's lines with their boxes and recognition scores, in the blob's derived folder.
SIDECAR = "ocr_lines.json.zst"


class PluginExit(IntEnum):
    """How the OpenProcessor plugin ends OCRmyPDF, beside OCRmyPDF's own codes."""

    unavailable = 40
    auth = 41
    refused = 42


def _command(source: Path, target: Path, *, image: bool, options: list[str]) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "ocrmypdf",
        "--mode",
        "skip",
        "--output-type",
        "pdf",
        "--language",
        LANGUAGE,
        *options,
        # The result is a derived copy for viewing; the signed original is never changed.
        "--invalidate-digital-signatures",
    ]
    if image:
        command += ["--image-dpi", str(IMAGE_DPI)]
    return [*command, str(source), str(target)]


def arguments(source: Path, target: Path, *, image: bool) -> list[str]:
    """The command line of one run with Tesseract."""
    options = ["--jobs", str(JOBS), "--tesseract-timeout", str(PAGE_TIMEOUT_S)]
    return _command(source, target, image=image, options=options)


def openprocessor_arguments(source: Path, target: Path, *, image: bool, lines: Path) -> list[str]:
    """The command line of one run with OpenProcessor; each page's lines go to ``lines``."""
    # One page at a time: the service works on one image per call, and one client stays warm.
    options = ["--plugin", PLUGIN, "--jobs", "1", "--openpapers-lines-dir", str(lines)]
    return _command(source, target, image=image, options=options)


def _run(command: list[str], pages: int) -> None:
    finished = run_bounded(command, timeout_s=BASE_TIMEOUT_S + PAGE_TIMEOUT_S * max(pages, 1))
    if finished.timed_out:
        raise Permanent("ocr_timeout")
    match finished.returncode:
        case ExitCode.ok:
            return
        case ExitCode.encrypted_pdf:
            raise Permanent("encrypted")
        case ExitCode.input_file:
            raise Permanent("ocr_unreadable")
        case ExitCode.missing_dependency | ExitCode.bad_args:
            raise Permanent("ocr_setup")
        case PluginExit.unavailable:
            raise Waiting("openprocessor_unavailable")
        case PluginExit.auth:
            raise Permanent("openprocessor_auth")
        case PluginExit.refused:
            raise Permanent("openprocessor_refused")
        case code if code < 0:
            raise Transient("ocr_killed")
        case _:
            raise Permanent("ocr_failed")


def _save_lines(folder: Path, target: Path) -> None:
    pages = sorted(
        (json.loads(path.read_bytes()) for path in folder.glob("*.json")), key=lambda p: p["n"]
    )
    saved = json.dumps({"engine": "openprocessor", "pages": pages}, ensure_ascii=False)
    write_atomic(target, codec.compress(saved.encode()))


def run_openprocessor_ocr(source: Path, target: Path, *, image: bool, pages: int) -> None:
    """:func:`run_ocr` with OpenProcessor; writes ``SIDECAR`` next to ``target``."""
    with tempfile.TemporaryDirectory(prefix="openpapers-ocr-") as folder:
        _run(openprocessor_arguments(source, target, image=image, lines=Path(folder)), pages)
        _save_lines(Path(folder), target.with_name(SIDECAR))


def run_ocr(source: Path, target: Path, *, image: bool, pages: int) -> None:
    """Write a searchable PDF of ``source`` (a PDF or an image) to ``target``."""
    _run(arguments(source, target, image=image), pages)
