"""Apache Tika server ``/rmeta/text``: the plain text of a format nothing else reads.

https://cwiki.apache.org/confluence/display/TIKA/TikaServer#TikaServer-RecursiveMetadataandContent
"""

from __future__ import annotations

from pathlib import Path

import httpx

from .errors import Permanent, Transient, check_response

TIMEOUT_S = 120.0
_SERVICE = "tika"
_CONTENT = "X-TIKA:content"


class TikaClient:
    """Text of a file and of what is inside it."""

    def __init__(self, base_url: str, *, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(base_url=base_url, timeout=TIMEOUT_S, transport=transport)

    def text(self, source: Path) -> str:
        """The text of the file and its embedded files, one after the other."""
        try:
            with source.open("rb") as handle:
                response = self._http.put(
                    "/rmeta/text", content=handle.read(), headers={"Accept": "application/json"}
                )
        except httpx.TransportError:
            raise Transient("tika_unavailable") from None
        check_response(response, _SERVICE)
        try:
            parts = response.json()
            texts = [str(part.get(_CONTENT) or "").strip() for part in parts]
        except (ValueError, AttributeError, TypeError):
            raise Permanent("tika_answer") from None
        return "\n\n".join(text for text in texts if text)
