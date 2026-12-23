"""OpenProcessor as an OCRmyPDF engine, loaded with ``--plugin`` (plan 10.3).

The hooks and ``generate_ocr`` are those of OCRmyPDF's plugin interface
(https://ocrmypdf.readthedocs.io/en/latest/plugins.html). ``--ocr-engine`` takes only the built-in
names, so this plugin is chosen by being loaded: its ``check_options`` names itself in the options,
and the Tesseract plugin, which acts only when selected, stands aside.

The route keeps at most 128 lines of an image and shrinks its long side to 1920 px, so a page is
read in overlapping horizontal bands. It returns lines, not words: a line's words get widths in
proportion to their characters, which is an approximation.

Settings and the key come from the environment and the secret files, as everywhere else.
"""

from __future__ import annotations

import io
import json
import re
from argparse import ArgumentParser
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, cast

from ocrmypdf import hookimpl
from ocrmypdf.exceptions import ExitCode, ExitCodeException
from ocrmypdf.models.ocr_element import BoundingBox, OcrClass, OcrElement
from ocrmypdf.pluginspec import OcrEngine, OrientationConfidence
from PIL import Image

from ..clients.errors import Permanent, Waiting
from ..clients.openprocessor import OpenProcessorClient, Region
from ..settings import Settings
from . import LANGUAGE, PluginExit

if TYPE_CHECKING:
    from ocrmypdf._options import OcrOptions

# Pixels of the page image: about 3.3 inches at 300 dpi, and a line of up to 64 px is whole in
# one of two neighbouring bands.
BAND_HEIGHT = 1000
OVERLAP = 64
# The route's limit on an image's long side.
MAX_SIDE = 1920
# The route keeps 128 lines and then drops the low scores, so an answer near 128 may have lost
# some: the band is read again in halves.
CROWDED = 100
SMALLEST_SPLIT = 4 * OVERLAP
# Two answers for the same place from neighbouring bands: this share of the smaller one.
SAME_PLACE = 0.5

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Line:
    """One line in pixels of the page: ``box`` is left, top, right, bottom."""

    text: str
    box: Box
    score: float | None


def _line(region: Region, scale: float, top: int) -> Line:
    xs = [x / scale for x in region.box[0::2]]
    ys = [y / scale + top for y in region.box[1::2]]
    box = (round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2))
    return Line(region.text.strip(), box, region.rec_score)


def _read_band(
    image: Image.Image, top: int, bottom: int, client: OpenProcessorClient
) -> Iterator[list[Line]]:
    band = image.crop((0, top, image.width, bottom))
    scale = min(1.0, MAX_SIDE / image.width)
    if scale < 1.0:
        band = band.resize((MAX_SIDE, max(1, round(band.height * scale))))
    sent = io.BytesIO()
    band.save(sent, format="PNG")
    regions = client.read(sent.getvalue())
    if len(regions) >= CROWDED and bottom - top > SMALLEST_SPLIT:
        middle = (top + bottom) // 2
        yield from _read_band(image, top, middle + OVERLAP // 2, client)
        yield from _read_band(image, middle - OVERLAP // 2, bottom, client)
        return
    yield [line for region in regions if (line := _line(region, scale, top)).text]


def _bands(height: int) -> Iterator[tuple[int, int]]:
    top = 0
    while True:
        bottom = min(top + BAND_HEIGHT, height)
        yield top, bottom
        if bottom == height:
            return
        top = bottom - OVERLAP


def _area(box: Box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _same_place(first: Box, second: Box) -> bool:
    shared = (
        max(first[0], second[0]),
        max(first[1], second[1]),
        min(first[2], second[2]),
        min(first[3], second[3]),
    )
    smaller = min(_area(first), _area(second))
    return smaller > 0 and _area(shared) / smaller >= SAME_PLACE


def _merge(found: list[Line], band: Sequence[Line]) -> None:
    """Add a band's lines. A line the band before saw too, whole or cut off at its edge, is kept
    once, as the larger of the two."""
    before = len(found)
    for line in band:
        for index in range(before):
            if _same_place(found[index].box, line.box):
                if _area(line.box) > _area(found[index].box):
                    found[index] = line
                break
        else:
            found.append(line)


def read_page(image: Image.Image, client: OpenProcessorClient) -> list[Line]:
    """Every line of a page image, top to bottom."""
    if image.mode not in ("L", "RGB"):
        image = image.convert("RGB")
    found: list[Line] = []
    for top, bottom in _bands(image.height):
        for band in _read_band(image, top, bottom, client):
            _merge(found, band)
    return sorted(found, key=lambda line: ((line.box[1] + line.box[3]) / 2, line.box[0]))


def words_of(line: Line) -> list[tuple[str, Box]]:
    """The line's words, each as wide as its share of the line's characters."""
    left, top, right, bottom = line.box
    per_character = (right - left) / len(line.text)
    return [
        (
            word.group(),
            (left + word.start() * per_character, top, left + word.end() * per_character, bottom),
        )
        for word in re.finditer(r"\S+", line.text)
    ]


def _element(line: Line) -> OcrElement:
    return OcrElement(
        ocr_class=OcrClass.LINE,
        bbox=BoundingBox(*line.box),
        confidence=line.score,
        children=[
            OcrElement(
                ocr_class=OcrClass.WORD,
                bbox=BoundingBox(*box),
                text=word,
                confidence=line.score,
            )
            for word, box in words_of(line)
        ],
    )


def _save(folder: Path, number: int, lines: Sequence[Line], width: int, height: int) -> None:
    """One page's lines for the sidecar; boxes in fractions of the page, from the top left."""
    saved = [
        {
            "t": line.text,
            "b": [
                line.box[0] / width,
                line.box[1] / height,
                line.box[2] / width,
                line.box[3] / height,
            ],
            "s": line.score,
        }
        for line in lines
    ]
    target = folder / f"{number}.json"
    target.write_text(json.dumps({"n": number, "lines": saved}), encoding="utf-8")


@cache
def _client() -> OpenProcessorClient:
    settings = Settings()
    key = settings.op_inference_key
    if key is None:
        raise Permanent("openprocessor_auth")
    return OpenProcessorClient(settings.openprocessor_url, key.get_secret_value())


class _Unavailable(ExitCodeException):
    exit_code = cast("ExitCode", PluginExit.unavailable)


class _Unauthorised(ExitCodeException):
    exit_code = cast("ExitCode", PluginExit.auth)


class _Refused(ExitCodeException):
    exit_code = cast("ExitCode", PluginExit.refused)


class OpenProcessorEngine(OcrEngine):
    """PP-OCRv6 behind OpenProcessor's API."""

    @staticmethod
    def version() -> str:
        return "PP-OCRv6"

    @staticmethod
    def creator_tag(options: OcrOptions) -> str:
        return "OpenProcessor PP-OCRv6"

    def __str__(self) -> str:
        return "OpenProcessor PP-OCRv6"

    @staticmethod
    def languages(options: OcrOptions) -> set[str]:
        return {LANGUAGE}

    @staticmethod
    def get_orientation(input_file: Path, options: OcrOptions) -> OrientationConfidence:
        # The route does not tell which way up a page is.
        return OrientationConfidence(angle=0, confidence=0.0)

    @staticmethod
    def supports_generate_ocr() -> bool:
        return True

    @staticmethod
    def generate_ocr(
        input_file: Path, options: OcrOptions, page_number: int = 0
    ) -> tuple[OcrElement, str]:
        with Image.open(input_file) as image:
            width, height = image.size
            dpi = float(image.info.get("dpi", (72, 72))[0])
            try:
                lines = read_page(image, _client())
            except Waiting:
                raise _Unavailable from None
            except Permanent as error:
                if error.code == "openprocessor_auth":
                    raise _Unauthorised from None
                raise _Refused from None
        folder = getattr(options, "openpapers_lines_dir", None)
        if folder:
            _save(Path(folder), page_number + 1, lines, width, height)
        page = OcrElement(
            ocr_class=OcrClass.PAGE,
            bbox=BoundingBox(0, 0, width, height),
            dpi=dpi,
            page_number=page_number,
            children=[_element(line) for line in lines],
        )
        return page, "\n".join(line.text for line in lines)

    @staticmethod
    def generate_hocr(
        input_file: Path, output_hocr: Path, output_text: Path, options: OcrOptions
    ) -> None:
        raise NotImplementedError("generate_ocr is this engine's interface")

    @staticmethod
    def generate_pdf(
        input_file: Path, output_pdf: Path, output_text: Path, options: OcrOptions
    ) -> None:
        raise NotImplementedError("generate_ocr is this engine's interface")


@hookimpl
def add_options(parser: ArgumentParser) -> None:
    parser.add_argument("--openpapers-lines-dir", help="Folder for each page's lines")


@hookimpl
def check_options(options: OcrOptions) -> None:
    options.ocr_engine = "openprocessor"


@hookimpl
def get_ocr_engine(options: OcrOptions | None) -> OcrEngine:
    return OpenProcessorEngine()
