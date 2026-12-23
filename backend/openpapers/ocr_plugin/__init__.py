"""OCR of scans with OCRmyPDF 17 and its built-in Tesseract engine.

OCRmyPDF runs as its own program (``python -m ocrmypdf``), as its documentation advises for
services (https://ocrmypdf.readthedocs.io/en/latest/api.html): a crash or a hang ends that process
alone. ``--mode skip`` leaves pages that already have text as they are. The OpenProcessor engine
(phase 2) is an OCRmyPDF plugin in this package.
"""

from __future__ import annotations

import sys
from pathlib import Path

from ocrmypdf.exceptions import ExitCode

from ..clients.errors import Permanent, Transient
from ..clients.process import run_bounded

PAGE_TIMEOUT_S = 60
# Starting up, rasterising and writing the PDF, on top of the pages.
BASE_TIMEOUT_S = 300
JOBS = 2
# Scans and photos often claim no resolution or a meaningless one; OCRmyPDF then refuses them.
IMAGE_DPI = 300
LANGUAGE = "eng"


def arguments(source: Path, target: Path, *, image: bool) -> list[str]:
    """The command line of one run."""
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
        "--jobs",
        str(JOBS),
        "--tesseract-timeout",
        str(PAGE_TIMEOUT_S),
        # The result is a derived copy for viewing; the signed original is never changed.
        "--invalidate-digital-signatures",
    ]
    if image:
        command += ["--image-dpi", str(IMAGE_DPI)]
    return [*command, str(source), str(target)]


def run_ocr(source: Path, target: Path, *, image: bool, pages: int) -> None:
    """Write a searchable PDF of ``source`` (a PDF or an image) to ``target``."""
    finished = run_bounded(
        arguments(source, target, image=image),
        timeout_s=BASE_TIMEOUT_S + PAGE_TIMEOUT_S * max(pages, 1),
    )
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
        case code if code < 0:
            raise Transient("ocr_killed")
        case _:
            raise Permanent("ocr_failed")
