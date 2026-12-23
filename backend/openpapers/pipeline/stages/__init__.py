"""One module per stage; ``HANDLERS`` maps a stage to what does it. Each is safe to run again.

``store`` is not here: it takes the name of an upload as well (``runner.store_upload``).
"""

from __future__ import annotations

from collections.abc import Callable

from ..context import Context
from ..rows import BlobFacts
from . import analyze, chunk, classify, convert, embed, layout, ocr

HANDLERS: dict[str, Callable[[Context, BlobFacts], None]] = {
    "analyze": analyze.run,
    "convert": convert.run,
    "ocr": ocr.run,
    "layout": layout.run,
    "chunk": chunk.run,
    "classify": classify.run,
    "embed": embed.run,
}
