"""Reading an IMAP folder with ``imap-tools``, without changing anything on the server.

https://github.com/ikvk/imap_tools (1.17.2): ``MailBox(host, port, timeout=...)`` speaks TLS and
checks the certificate, ``login(user, password, initial_folder=...)``, ``folder.status`` for
UIDVALIDITY and ``fetch(AND(uid=U(first, "*")), mark_seen=False, limit=...)``.
"""

from __future__ import annotations

import imaplib
import importlib
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Protocol

from pydantic import SecretStr

from .errors import Permanent, Transient

TIMEOUT_S = 30


@dataclass(frozen=True)
class MailServer:
    """Where one folder is and how to sign in."""

    host: str
    port: int
    username: str
    password: SecretStr
    folder: str


class Mailbox(Protocol):
    """An open folder."""

    def uid_validity(self) -> int: ...

    def after(self, uid: int, limit: int) -> Iterator[tuple[int, bytes]]:
        """``(uid, message)`` above ``uid``, the oldest first."""
        ...


def _imap_tools() -> Any:
    # Loaded when mail is read: only the worker that polls needs it, and it ships no types.
    return importlib.import_module("imap_tools")


class _ImapToolsBox:
    def __init__(self, box: Any, folder: str) -> None:
        self._box = box
        self._folder = folder

    def uid_validity(self) -> int:
        return int(self._box.folder.status(self._folder, ["UIDVALIDITY"])["UIDVALIDITY"])

    def after(self, uid: int, limit: int) -> Iterator[tuple[int, bytes]]:
        tools = _imap_tools()
        criteria = tools.AND(uid=tools.U(str(uid + 1), "*"))
        found = self._box.fetch(criteria, mark_seen=False, limit=limit)
        for message in found:
            # "n:*" always names the newest message, even when its uid is below n.
            if message.uid is not None and int(message.uid) > uid:
                yield int(message.uid), message.obj.as_bytes()


@contextmanager
def open_mailbox(server: MailServer) -> Iterator[Mailbox]:
    """Sign in for the length of the block. Errors carry a code, never the server's words."""
    tools = _imap_tools()
    try:
        with tools.MailBox(server.host, server.port, timeout=TIMEOUT_S).login(
            server.username, server.password.get_secret_value(), initial_folder=server.folder
        ) as box:
            yield _ImapToolsBox(box, server.folder)
    except tools.MailboxLoginError:
        raise Permanent("imap_auth") from None
    except (OSError, imaplib.IMAP4.error):
        raise Transient("imap_unavailable") from None
