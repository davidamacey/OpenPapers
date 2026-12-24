"""Sessions: a random token; Redis keeps only its keyed hash and what it stands for, with expiry.

Provenance: adapted from OpenSuite's portal/auth/sessions.py (commit b724b6f).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import UUID

from pydantic import SecretStr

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


class Tokens:
    """Make, resolve and end tokens of one kind (``prefix``), each good for ``max_age_s``."""

    def __init__(
        self, redis: KeyValue, secret: SecretStr | None, prefix: str, max_age_s: int
    ) -> None:
        self._redis = redis
        self._secret = secret
        self._prefix = prefix
        self._max_age_s = max_age_s

    def _key(self, token: str) -> str:
        if self._secret is None:
            raise not_ready()
        mac = hmac.new(self._secret.get_secret_value().encode(), token.encode(), hashlib.sha256)
        return self._prefix + mac.hexdigest()

    async def put(self, value: str) -> tuple[str, datetime]:
        """A new token that stands for ``value`` and when it ends."""
        token = secrets.token_urlsafe(_TOKEN_BYTES)
        await self._redis.set(self._key(token), value, ex=self._max_age_s)
        return token, datetime.now(UTC) + timedelta(seconds=self._max_age_s)

    async def value(self, token: str) -> str | None:
        """What a live token stands for."""
        if not 0 < len(token) <= _MAX_TOKEN_CHARS:
            return None
        value = await self._redis.get(self._key(token))
        if value is None:
            return None
        return str(value.decode() if isinstance(value, bytes) else value)

    async def end(self, token: str) -> None:
        """Forget the token."""
        await self._redis.delete(self._key(token))


class Sessions(Tokens):
    """The sign-in sessions: a token stands for a person."""

    def __init__(self, redis: KeyValue, settings: Settings) -> None:
        super().__init__(redis, settings.session_secret, _PREFIX, settings.session_max_age_s)

    async def create(self, person: UUID) -> tuple[str, datetime]:
        """A new session of this person and when it ends."""
        return await self.put(str(person))

    async def resolve(self, token: str) -> UUID | None:
        """The person behind a live session."""
        value = await self.value(token)
        return None if value is None else UUID(value)
