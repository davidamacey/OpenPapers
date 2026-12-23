"""Opaque page cursors: signed, so that a client cannot make one up.

A cursor holds public values only; it is readable by whoever holds it.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from typing import Any

from pydantic import SecretStr

from .errors import bad_request, not_ready

_MAC_BYTES = 16
_MAX_CHARS = 512


def _mac(secret: SecretStr | None, body: bytes) -> bytes:
    if secret is None:
        raise not_ready()
    return hmac.new(secret.get_secret_value().encode(), body, hashlib.sha256).digest()[:_MAC_BYTES]


def encode(secret: SecretStr | None, payload: dict[str, Any]) -> str:
    """The cursor of a payload."""
    body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(_mac(secret, body) + body).decode().rstrip("=")


def decode(secret: SecretStr | None, cursor: str) -> dict[str, Any]:
    """The payload of a cursor this server made."""
    refused = bad_request("That page cursor is not valid.")
    if len(cursor) > _MAX_CHARS:
        raise refused
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
    except (binascii.Error, ValueError):
        raise refused from None
    mac, body = raw[:_MAC_BYTES], raw[_MAC_BYTES:]
    if not hmac.compare_digest(mac, _mac(secret, body)):
        raise refused
    payload: dict[str, Any] = json.loads(body)
    return payload
