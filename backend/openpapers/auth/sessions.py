"""Sessions: a random token; Redis keeps only its keyed hash and the person, with expiry.

Provenance: adapted from OpenSuite's portal/auth/sessions.py (commit b724b6f).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from ..errors import not_ready
from ..settings import Settings

_PREFIX = "openpapers:session:"
_TOKEN_BYTES = 32
_MAX_TOKEN_CHARS = 128


class KeyValue(Protocol):
    """The three Redis commands sessions need; each is awaited."""

    def set(self, name: str, value: str, /, ex: int) -> Any:
        """Keep a value for ``ex`` seconds."""

    def get(self, name: str, /) -> Any:
        """The value, or nothing."""

    def delete(self, name: str, /) -> Any:
        """Forget a value."""


class Sessions:
    """Make, resolve and end sessions."""

    def __init__(self, redis: KeyValue, settings: Settings) -> None:
        self._redis = redis
        self._settings = settings

    def _key(self, token: str) -> str:
        secret = self._settings.session_secret
        if secret is None:
            raise not_ready()
        mac = hmac.new(secret.get_secret_value().encode(), token.encode(), hashlib.sha256)
        return _PREFIX + mac.hexdigest()

    async def create(self, person: UUID) -> tuple[str, datetime]:
        """A new token for this person and when it ends."""
        token = secrets.token_urlsafe(_TOKEN_BYTES)
        max_age = self._settings.session_max_age_s
        await self._redis.set(self._key(token), str(person), ex=max_age)
        return token, datetime.now(UTC) + timedelta(seconds=max_age)

    async def resolve(self, token: str) -> UUID | None:
        """The person behind a live token."""
        if not 0 < len(token) <= _MAX_TOKEN_CHARS:
            return None
        value = await self._redis.get(self._key(token))
        if value is None:
            return None
        return UUID(value.decode() if isinstance(value, bytes) else value)

    async def end(self, token: str) -> None:
        """Forget the session."""
        await self._redis.delete(self._key(token))
