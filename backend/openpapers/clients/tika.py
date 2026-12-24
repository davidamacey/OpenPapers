"""Apache Tika server ``/rmeta/text``: the plain text of a format nothing else reads.

https://cwiki.apache.org/confluence/display/TIKA/TikaServer#TikaServer-RecursiveMetadataandContent
``writeLimit`` (characters, over the whole document since Tika 2.0) and ``maxEmbeddedResources``
are the server's own limits; the answer is also cut off here by size.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from .errors import Permanent, Transient, check_response

TIMEOUT_S = 120.0
WRITE_LIMIT = 1_000_000
MAX_EMBEDDED = 100
# JSON escapes and metadata on top of the text.
MAX_ANSWER_BYTES = 20 * 1024 * 1024
_SERVICE = "tika"
_CONTENT = "X-TIKA:content"


class TikaClient:
    """Text of a file and of what is inside it."""

    def __init__(self, base_url: str, *, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=TIMEOUT_S, transport=transport)

    def _answer(self, source: Path) -> bytes:
        headers = {
            "Accept": "application/json",
            "Content-Length": str(source.stat().st_size),
            "writeLimit": str(WRITE_LIMIT),
            "maxEmbeddedResources": str(MAX_EMBEDDED),
        }
        received = bytearray()
        with (
            source.open("rb") as handle,
            self._http.stream("PUT", "/rmeta/text", content=handle, headers=headers) as response,
        ):
            check_response(response, _SERVICE)
            for part in response.iter_bytes():
                received += part
                if len(received) > MAX_ANSWER_BYTES:
                    raise Permanent("tika_too_long")
        return bytes(received)

    def text(self, source: Path) -> str:
        """The text of the file and its embedded files, one after the other."""
        try:
            answer = self._answer(source)
        except httpx.TransportError:
            raise Transient("tika_unavailable") from None
        try:
            texts = [str(part.get(_CONTENT) or "").strip() for part in json.loads(answer)]
        except (ValueError, AttributeError, TypeError):
            raise Permanent("tika_answer") from None
        return "\n\n".join(text for text in texts if text)
