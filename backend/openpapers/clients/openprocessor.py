"""OpenProcessor's ``POST /ocr/predict`` (PP-OCRv6), one image at a time.

The shape is read from OpenProcessor's ``src/routers/ocr.py``: lines only, each a quad box in pixels
``[x1, y1, .. x4, y4]``, at most 128 per image. The key needs the ``inference`` scope alone. The
batch route gives no boxes and is never used.
"""

from __future__ import annotations

import httpx
from pydantic import BaseModel, Field, ValidationError

from .errors import Permanent, Transient, Waiting, check_response

# Its Triton server unloads an idle model, so the first call may wait for a load.
FIRST_TIMEOUT_S = 60.0
TIMEOUT_S = 15.0
MIN_DET_SCORE = 0.5
# The route's default of 0.8 drops much of a scanned page.
MIN_REC_SCORE = 0.3
_SERVICE = "openprocessor"


class Region(BaseModel):
    """One line of text the route found."""

    text: str
    box: list[float] = Field(min_length=8, max_length=8)
    det_score: float
    rec_score: float | None = None


class _Answer(BaseModel):
    regions: list[Region]


class OpenProcessorClient:
    """The OCR route with a cold first call."""

    def __init__(self, base_url: str, key: str, *, transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {key}"},
            transport=transport,
        )
        self._warm = False

    def read(self, png: bytes) -> list[Region]:
        """The lines of one image, in the route's reading order.

        A service that is down or busy raises :class:`Waiting`: the work waits for it.
        """
        try:
            response = self._http.post(
                "/ocr/predict",
                params={"min_det_score": MIN_DET_SCORE, "min_rec_score": MIN_REC_SCORE},
                files={"image": ("page.png", png, "image/png")},
                timeout=TIMEOUT_S if self._warm else FIRST_TIMEOUT_S,
            )
            check_response(response, _SERVICE)
        except httpx.TransportError:
            raise Waiting(f"{_SERVICE}_unavailable") from None
        except Transient as error:
            raise Waiting(error.code) from None
        self._warm = True
        try:
            return _Answer.model_validate_json(response.content).regions
        except ValidationError:
            raise Permanent(f"{_SERVICE}_answer") from None
