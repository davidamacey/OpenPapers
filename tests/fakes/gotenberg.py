"""Gotenberg's conversion routes from recorded answers; keeps the form that was posted."""

from __future__ import annotations

import base64
import email.parser
import email.policy
import json
from dataclasses import dataclass
from pathlib import Path

import httpx

RECORDED = Path(__file__).resolve().parents[1] / "fixtures" / "services" / "gotenberg"
PDF = (RECORDED / "converted.pdf").read_bytes()
ERRORS = json.loads((RECORDED / "errors.json").read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Posted:
    """One request: its path, form fields, files by name and the basic-auth pair."""

    path: str
    fields: dict[str, str]
    files: dict[str, bytes]
    auth: str | None


def _posted(request: httpx.Request) -> Posted:
    head = f"Content-Type: {request.headers['content-type']}\r\n\r\n".encode()
    form = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(head + request.read())
    fields: dict[str, str] = {}
    files: dict[str, bytes] = {}
    for part in form.iter_parts():
        name = str(part.get_param("name", header="content-disposition"))
        content = part.get_payload(decode=True)
        assert isinstance(content, bytes)
        if filename := part.get_filename():
            files[filename] = content
        else:
            fields[name] = content.decode()
    header = request.headers.get("authorization")
    auth = base64.b64decode(header.removeprefix("Basic ")).decode() if header else None
    return Posted(request.url.path, fields, files, auth)


class FakeGotenberg:
    """``transport`` answers with the PDF, or with the recorded error named by ``error``."""

    def __init__(self, error: str | None = None) -> None:
        self.error = error
        self.posted: list[Posted] = []
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        self.posted.append(_posted(request))
        if self.error:
            found = ERRORS[self.error]
            return httpx.Response(found["status"], text=found["body"])
        return httpx.Response(200, content=PDF, headers={"content-type": "application/pdf"})
