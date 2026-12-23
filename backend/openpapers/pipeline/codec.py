"""zstd for the derived JSON files, with python-zstandard.

https://python-zstandard.readthedocs.io/en/latest/decompressor.html . Imported on first use, so
only the code that reads or writes these files needs the library.
"""

from __future__ import annotations

import importlib
import io
from types import ModuleType

from ..clients.errors import Permanent

# The largest derived file the pipeline reads into memory.
MAX_BYTES = 512 * 1024 * 1024
_BLOCK = 1024 * 1024


def _zstandard() -> ModuleType:
    return importlib.import_module("zstandard")


def compress(data: bytes) -> bytes:
    return bytes(_zstandard().ZstdCompressor().compress(data))


def decompress(data: bytes, max_bytes: int = MAX_BYTES) -> bytes:
    """At most ``max_bytes``: a file that unpacks to more is refused."""
    out = bytearray()
    with _zstandard().ZstdDecompressor().stream_reader(io.BytesIO(data)) as reader:
        while block := reader.read(_BLOCK):
            out += block
            if len(out) > max_bytes:
                raise Permanent("derived_too_big")
    return bytes(out)
