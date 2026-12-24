"""E-mail in (plan 2): new messages of a folder become documents; the pipeline files their
attachments as child documents with the same owner, visibility, readers and tags."""

from __future__ import annotations

import email
import logging
import tempfile
from dataclasses import dataclass, replace
from email import policy
from email.message import EmailMessage
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import SecretStr

from ...clients.errors import Busy, Permanent, StepError
from ...clients.imap import MailServer
from ...repos import sources
from ...services.uploads import clean_filename
from ..ingest import (
    IngestContext,
    NewFile,
    add_document,
    place_again,
    reraise_setup_fault,
    start,
)

POLL_LIMIT = 50
POLL_HOLD_S = 1800
_TITLE_CHARS = 200

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Filing:
    """How a message is filed."""

    visibility: str
    tags: tuple[str, ...] = ()


def _header(message: EmailMessage, name: str) -> str:
    try:
        return str(message.get(name, ""))
    except (ValueError, IndexError, KeyError):
        return ""  # A header too broken to decode matches nothing.


def filing(message: EmailMessage, rules: list[dict[str, Any]], visibility: str) -> Filing | None:
    """With no rules every message is filed; with rules, only one that a rule matches. Tags add
    up; the last matching rule that names a visibility sets it."""
    if not rules:
        return Filing(visibility)
    matched: Filing | None = None
    for rule in rules:
        if all(
            rule[key].casefold() in _header(message, header).casefold()
            for key, header in (("from", "From"), ("to", "To"), ("subject", "Subject"))
            if key in rule
        ):
            before = matched or Filing(visibility)
            matched = replace(
                before,
                visibility=rule.get("visibility", before.visibility),
                tags=tuple(dict.fromkeys((*before.tags, *rule.get("tags", ())))),
            )
    return matched


def _take(ingest: IngestContext, source: Any, rules: list[dict[str, Any]], raw: bytes) -> None:
    message = email.message_from_bytes(raw, policy=policy.default)
    filed = filing(message, rules, source.default_visibility)
    if filed is None:
        return
    title = " ".join(_header(message, "Subject").split())[:_TITLE_CHARS] or "E-mail"
    # Not "*.part": the sweep of abandoned uploads leaves it alone.
    staging = ingest.pipeline.paths.root / "staging"
    staging.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=staging, suffix=".eml") as file:
        file.write(raw)
        file.flush()
        stored = ingest.pipeline.engine.store(Path(file.name))
        # A message with few header lines looks like text; it came as a message.
        stored = stored.model_copy(update={"mime": "message/rfc822", "kind": "email"})
        name = f"{PurePosixPath(clean_filename(title.replace('/', ' '))).name}.eml"
        new = NewFile(source.owner_id, source.id, title, name, filed.visibility, filed.tags)
        with ingest.sessions.begin() as session:
            made = add_document(session, stored, new)
        place_again(ingest.pipeline, stored.sha256, Path(file.name))
    if made is not None:
        start(ingest.pipeline, made[0])


def _password(ingest: IngestContext, name: str) -> SecretStr:
    try:
        value = (ingest.secrets_dir / name).read_text("utf-8").rstrip("\r\n")
    except OSError:
        raise Permanent("mail_secret_missing") from None
    return SecretStr(value)


def _poll(ingest: IngestContext, source: Any) -> None:
    with ingest.sessions.begin() as session:
        account = sources.account(session, source.id)
    if account is None:
        raise Permanent("mail_not_declared")
    server = MailServer(
        account.host,
        account.port,
        account.username,
        _password(ingest, account.secret_name),
        account.folder,
    )
    with ingest.mailbox(server) as box:
        validity = box.uid_validity()
        # A folder made anew numbers again; what is already held is not filed twice.
        last = account.last_uid if account.uid_validity in (None, validity) else 0
        for uid, raw in box.after(last, POLL_LIMIT):
            try:
                _take(ingest, source, account.rules, raw)
            except Permanent as error:
                reraise_setup_fault(error)
                log.warning("a message was refused: %s", error.code)
            with ingest.sessions.begin() as session:
                sources.read_up_to(session, account.id, uid, validity)


def poll_source(ingest: IngestContext, source_id: int) -> None:
    """Read one mailbox, one worker at a time, and record how it went."""
    try:
        with ingest.slot(f"openpapers:source:{source_id}", hold_s=POLL_HOLD_S):
            with ingest.sessions.begin() as session:
                source = sources.get(session, source_id)
            if source is None or not source.enabled or source.kind != "mail":
                return
            try:
                _poll(ingest, source)
                state = "ok"
            except StepError as error:
                state = error.code
            with ingest.sessions.begin() as session:
                sources.scanned(session, source_id, state)
    except Busy:
        return


def poll_all(ingest: IngestContext) -> None:
    """Read every mailbox that is on."""
    with ingest.sessions.begin() as session:
        found = sources.enabled(session, "mail")
    for source_id in found:
        poll_source(ingest, source_id)
