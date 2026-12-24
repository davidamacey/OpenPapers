"""Gotenberg 9 (LibreOffice and Chromium routes) over HTTP, one PDF per call.

Routes and form fields, read at the v9.16.0 tag:
https://github.com/gotenberg/gotenberg/blob/v9.16.0/pkg/modules/libreoffice/routes.go and
.../chromium/routes.go. Gotenberg 9 refuses the Gotenberg 8 ``pdfa`` field; LibreOffice's own
export takes ``nativePdfa``. Network blocking and macros are the server's settings (compose).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import IO

import httpx

from .errors import Permanent, Transient, check_response

TIMEOUT_S = 120.0
USERNAME = "openpapers"
MAX_PDF_BYTES = 1024 * 1024 * 1024
PDFA = "PDF/A-2b"
_SERVICE = "gotenberg"
_MARKDOWN_TEMPLATE = (
    b'<!doctype html><html><head><meta charset="utf-8"></head>'
    b'<body>{{ toHTML "document.md" }}</body></html>'
)

Files = list[tuple[str, tuple[str, bytes | IO[bytes], str]]]


class GotenbergClient:
    """Converts to PDF and writes the answer to a file, atomically."""

    def __init__(
        self,
        base_url: str,
        *,
        password: str | None,
        username: str = USERNAME,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._http = httpx.Client(
            base_url=base_url,
            auth=(username, password) if password else None,
            timeout=TIMEOUT_S,
            transport=transport,
        )

    def _convert(self, route: str, files: Files, data: Mapping[str, str], target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(f"{target.name}.part")
        try:
            with self._http.stream("POST", route, files=files, data=dict(data)) as response:
                check_response(response, _SERVICE)
                size = 0
                with part.open("wb") as out:
                    for block in response.iter_bytes():
                        size += len(block)
                        if size > MAX_PDF_BYTES:
                            raise Permanent("gotenberg_too_big")
                        out.write(block)
            os.replace(part, target)
        except httpx.TransportError:
            raise Transient("gotenberg_unavailable") from None
        finally:
            part.unlink(missing_ok=True)

    def office_to_pdf(self, source: Path, extension: str, target: Path) -> None:
        """LibreOffice route. The stored blob has no name, so the extension names its format."""
        with source.open("rb") as handle:
            self._convert(
                "/forms/libreoffice/convert",
                [("files", (f"document{extension}", handle, "application/octet-stream"))],
                {"nativePdfa": PDFA},
                target,
            )

    def html_to_pdf(self, html: bytes, target: Path) -> None:
        """Chromium route: the page must be called ``index.html``."""
        self._convert(
            "/forms/chromium/convert/html",
            [("files", ("index.html", html, "text/html"))],
            {},
            target,
        )

    def markdown_to_pdf(self, markdown: bytes, target: Path) -> None:
        """Chromium's Markdown route: Gotenberg renders the Markdown into the template."""
        self._convert(
            "/forms/chromium/convert/markdown",
            [
                ("files", ("index.html", _MARKDOWN_TEMPLATE, "text/html")),
                ("files", ("document.md", markdown, "text/markdown")),
            ],
            {},
            target,
        )
