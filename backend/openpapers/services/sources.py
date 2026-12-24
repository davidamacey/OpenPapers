"""Where documents come from: the declarations, the include list and the admin's requests.

Folders and mailboxes are declared in ``config/libraries.yaml`` and ``config/mail.yaml`` (see the
``.example`` files); the worker reads them. An admin may also add a folder, only below the places
the libraries compose file mounts.
"""

from __future__ import annotations

import logging
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal
from uuid import UUID

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from ..auth.local import subject_of
from ..errors import PapersError, bad_request, forbidden, not_found, not_ready
from ..queue import INGEST_QUEUE, QueueUnavailable
from ..repos import sources
from ..resources import Resources
from ..schemas import sources as wire
from ..schemas.documents import Visibility
from .people import Actor

log = logging.getLogger(__name__)

# The types that are indexed (plan D2), by extension; "jpeg" and "tiff" spell two of them longer.
INCLUDED = frozenset(
    (
        *("pdf", "doc", "docx", "odt", "rtf", "xls", "xlsx", "ods", "ppt", "pptx"),
        *("txt", "md", "eml", "msg", "jpg", "jpeg", "png", "tif", "tiff", "heic"),
    )
)
# Where docker-compose.libraries.yaml mounts the folders.
MOUNTS = {"library": PurePosixPath("/libraries"), "scanner": PurePosixPath("/scanner")}
SCAN_TASK = "openpapers.pipeline.tasks.scan_source"
MAIL_QUEUE = "mail"
_Name = Annotated[str, Field(min_length=1, max_length=100)]


def extensions(include: list[str] | None = None) -> frozenset[str]:
    """The file types a folder takes: the list of plan D2, narrowed by the folder's own."""
    return INCLUDED if include is None else INCLUDED.intersection(include)


def included(rel_path: str, include: list[str] | None = None) -> bool:
    """Whether a file's type is on the list (plan D2); a folder's own list can only narrow it."""
    extension = PurePosixPath(rel_path).suffix.lower().lstrip(".")
    return extension in extensions(include)


class _Declared(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class FolderDeclaration(_Declared):
    """One entry of ``libraries.yaml``."""

    name: _Name
    kind: Literal["library", "scanner"] = "library"
    root: str
    owner: str
    visibility: Visibility = "private"
    include: list[str] | None = None


class MailRule(_Declared):
    """Every condition given must be in the message; then the tags and visibility apply."""

    sender: str | None = Field(default=None, alias="from")
    to: str | None = None
    subject: str | None = None
    tags: list[_Name] = Field(default_factory=list)
    visibility: Visibility | None = None


class MailDeclaration(_Declared):
    """One entry of ``mail.yaml``."""

    name: _Name
    owner: str
    host: str
    port: int = Field(default=993, ge=1, le=65535)
    username: str
    # The secret file's name; only ``imap_`` files, so no other secret can be sent to a server.
    secret: str = Field(pattern=r"^imap_[a-z0-9_]+$")
    folder: str = "INBOX"
    visibility: Visibility = "private"
    rules: list[MailRule] = Field(default_factory=list)


class _Folders(_Declared):
    libraries: list[FolderDeclaration] = Field(default_factory=list)


class _Mail(_Declared):
    accounts: list[MailDeclaration] = Field(default_factory=list)


def _read[Model: BaseModel](path: Path, model: type[Model]) -> Model | None:
    if not path.is_file():
        return None
    try:
        return model.model_validate(yaml.safe_load(path.read_text("utf-8")) or {})
    except (yaml.YAMLError, ValidationError) as error:
        # The type alone: the message quotes folders and addresses.
        log.error("%s is not valid (%s)", path.name, type(error).__name__)
        return None


def owner_subject(owner: str) -> str:
    """A login, or a whole subject such as ``gate:<user>``."""
    return owner if ":" in owner else subject_of(owner)


def declare_folders(session: Session, path: Path) -> None:
    """Bring ``source`` in line with ``libraries.yaml``."""
    config = _read(path, _Folders)
    for folder in config.libraries if config else []:
        owner = sources.person_id(session, owner_subject(folder.owner))
        if owner is None:
            log.warning("a declared folder has no such owner and is left out")
            continue
        sources.declare(
            session,
            sources.SourceValues(
                folder.kind,
                folder.name,
                folder.root,
                owner,
                folder.visibility,
                {} if folder.include is None else {"include": folder.include},
            ),
        )


def declare_mail(session: Session, path: Path) -> None:
    """Bring ``source`` and ``mail_account`` in line with ``mail.yaml``."""
    config = _read(path, _Mail)
    for declared in config.accounts if config else []:
        owner = sources.person_id(session, owner_subject(declared.owner))
        if owner is None:
            log.warning("a declared mail account has no such owner and is left out")
            continue
        source_id = sources.declare(
            session,
            sources.SourceValues("mail", declared.name, None, owner, declared.visibility, {}),
        )
        sources.declare_account(
            session,
            sources.AccountValues(
                source_id,
                owner,
                declared.host,
                declared.port,
                declared.username,
                declared.secret,
                declared.folder,
                [rule.model_dump(by_alias=True, exclude_none=True) for rule in declared.rules],
            ),
        )


# The admin's requests


def _admin_only(actor: Actor) -> None:
    if not actor.is_admin:
        raise forbidden()


def _wire(row: Any, counts: tuple[int, int]) -> wire.Source:
    return wire.Source(
        id=row.public_id,
        kind=row.kind,
        name=row.name,
        root=row.root,
        visibility=row.default_visibility,
        enabled=row.enabled,
        last_scan_at=row.last_scan_at,
        scan_state=row.scan_state,
        waiting=counts[0],
        refused=counts[1],
    )


def _list(session: Session) -> wire.SourceList:
    counts = sources.file_counts(session)
    return wire.SourceList(
        items=[
            _wire(row, counts.get(row.id, (0, 0)))
            for row in sources.list_all(session)
            # Uploads are not a place to scan.
            if row.kind != "upload"
        ]
    )


def _one(session: Session, public_id: UUID) -> Any:
    row = sources.get(session, public_id)
    if row is None or row.kind == "upload":
        raise not_found()
    return row


def checked_root(kind: str, root: str) -> str:
    """A folder below the mount of its kind, written plainly."""
    path = PurePosixPath(root)
    mount = MOUNTS[kind]
    if str(path) != root or ".." in path.parts or not path.is_relative_to(mount) or path == mount:
        raise bad_request(f"The folder must be below {mount}.")
    return root


async def list_sources(db: AsyncSession, actor: Actor) -> wire.SourceList:
    """Every folder and mailbox."""
    _admin_only(actor)
    return await db.run_sync(_list)


async def add_source(db: AsyncSession, actor: Actor, body: wire.SourceIn) -> wire.Source:
    """A folder; its documents are the admin's who adds it."""
    _admin_only(actor)
    values = sources.SourceValues(
        body.kind,
        body.name,
        checked_root(body.kind, body.root),
        actor.id,
        body.visibility,
        {},
    )

    def add(session: Session) -> wire.Source:
        public_id = sources.add(session, values)
        if public_id is None:
            raise PapersError(409, "duplicate", "There is a folder of that name already.")
        return _wire(_one(session, public_id), (0, 0))

    made = await db.run_sync(add)
    await db.commit()
    return made


async def change_source(
    db: AsyncSession, actor: Actor, public_id: UUID, body: wire.SourceChange
) -> wire.Source:
    """Switch a source on or off, or change who sees what it brings in from now on."""
    _admin_only(actor)
    given = body.model_dump(exclude_unset=True)
    if any(value is None for value in given.values()):
        raise bad_request()
    values = {
        ("default_visibility" if name == "visibility" else name): value
        for name, value in given.items()
    }

    def change(session: Session) -> wire.Source:
        row = _one(session, public_id)
        if values:
            sources.change(session, row.id, **values)
        counts = sources.file_counts(session).get(row.id, (0, 0))
        return _wire(_one(session, public_id), counts)

    changed = await db.run_sync(change)
    await db.commit()
    return changed


async def scan_source(
    db: AsyncSession, resources: Resources, actor: Actor, public_id: UUID
) -> None:
    """Ask the worker to scan or poll now."""
    _admin_only(actor)
    row = await db.run_sync(lambda session: _one(session, public_id))
    await db.commit()
    try:
        await resources.queue.send(
            SCAN_TASK,
            {"source_id": row.id},
            queue=MAIL_QUEUE if row.kind == "mail" else INGEST_QUEUE,
        )
    except QueueUnavailable as error:
        log.error("the queue is unavailable: %s", error)
        raise not_ready() from None
