"""An ingest context on the harness's SQLite, with an engine, a scanner and a mailbox in memory."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
from collections.abc import Collection, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from api_harness import database
from sqlalchemy import Engine as SqlEngine
from sqlalchemy import insert, select, text
from sqlalchemy.orm import sessionmaker

from openpapers.clients.engine_models import (
    AnalyzeOutput,
    Attachment,
    MailHeaders,
    MailOutput,
    ScanEntry,
    SheetOutput,
    StoreOutput,
)
from openpapers.clients.imap import MailServer
from openpapers.db.models import Person, Team, TeamMember
from openpapers.pipeline.context import Context
from openpapers.pipeline.ingest import IngestContext
from openpapers.pipeline.paths import StorePaths
from openpapers.pipeline.records import SqlRecords
from openpapers.services.files import blob_path

KINDS = {".pdf": ("application/pdf", "pdf"), ".eml": ("message/rfc822", "email")}
# Later than any file a test writes, so the scanner folder's settling time has passed.
NOW = datetime(2100, 1, 1, tzinfo=UTC)


class FakeEngine:
    """``store`` places a copy unless the store has the bytes; ``mail`` answers what is set."""

    def __init__(self, store: Path) -> None:
        self.root = store
        self.mail_attachments: list[Attachment] = []
        self.parts: dict[str, bytes] = {}

    def store(self, path: Path) -> StoreOutput:
        data = path.read_bytes()
        sha256 = hashlib.sha256(data).digest()
        target = blob_path(self.root, sha256)
        existed = target.exists()
        if not existed:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        mime, kind = KINDS.get(path.suffix, ("application/pdf", "pdf"))
        return StoreOutput(
            sha256=sha256.hex(), size=len(data), mime=mime, kind=kind, existed=existed
        )

    def analyze(self, sha256: str, recipe: int, *, source_view: bool = False) -> AnalyzeOutput:
        raise NotImplementedError

    def sheet(self, sha256: str, recipe: int) -> SheetOutput:
        raise NotImplementedError

    def mail(self, sha256: str) -> MailOutput:
        # As the engine does, every call places the attachments the store lacks.
        for part, data in self.parts.items():
            self._place(part, data)
        return MailOutput(
            attachments=self.mail_attachments,
            body_html_path=None,
            headers=MailHeaders(
                cc=[], date=None, **{"from": None}, message_id=None, subject=None, to=[]
            ),
        )

    def _place(self, sha256: str, data: bytes) -> None:
        target = blob_path(self.root, bytes.fromhex(sha256))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def attach(self, filename: str, data: bytes) -> str:
        """An attachment the engine has placed; its hash."""
        sha256 = hashlib.sha256(data).digest()
        self.parts[sha256.hex()] = data
        self._place(sha256.hex(), data)
        self.mail_attachments.append(
            Attachment(sha256=sha256.hex(), filename=filename, mime="application/pdf")
        )
        return sha256.hex()


class FakeScanner:
    """The manifest comparison of ``papers-engine scan``, counting the files it hashes."""

    def __init__(self) -> None:
        self.hashed: list[str] = []

    def __call__(self, root: Path, manifest: Path, include: Collection[str]) -> list[ScanEntry]:
        known = {}
        for line in manifest.read_text().splitlines():
            entry = json.loads(line)
            known[entry["rel_path"]] = entry
        found = []
        for folder, _, names in os.walk(root):
            for name in names:
                path = Path(folder) / name
                rel = str(path.relative_to(root))
                if path.suffix.lower().lstrip(".") not in include:
                    continue
                stat = path.stat()
                old = known.pop(rel, None)
                if (
                    old is not None
                    and old["sha256"] is not None
                    and (old["size"], old["mtime"]) == (stat.st_size, int(stat.st_mtime))
                ):
                    change, sha256 = "unchanged", old["sha256"]
                else:
                    change = "new" if old is None else "modified"
                    self.hashed.append(rel)
                    sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
                found.append(
                    ScanEntry(
                        rel_path=rel,
                        size=stat.st_size,
                        mtime=int(stat.st_mtime),
                        sha256=sha256,
                        change=cast("Any", change),
                    )
                )
        found += [
            ScanEntry(rel_path=rel, size=e["size"], mtime=e["mtime"], sha256=None, change="removed")
            for rel, e in known.items()
        ]
        return sorted(found, key=lambda entry: entry.rel_path)


class FakeMailbox:
    def __init__(self) -> None:
        self.messages: list[tuple[int, bytes]] = []
        self.validity = 1
        self.servers: list[MailServer] = []

    def uid_validity(self) -> int:
        return self.validity

    def after(self, uid: int, limit: int) -> Iterator[tuple[int, bytes]]:
        return iter([(n, raw) for n, raw in self.messages if n > uid][:limit])

    @contextlib.contextmanager
    def open(self, server: MailServer) -> Iterator[FakeMailbox]:
        self.servers.append(server)
        yield self


class Sources:
    """One store, database, library folder and worker."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.store = tmp / "store"
        self.store.mkdir()
        self.database: SqlEngine = database()
        self.sessions = sessionmaker(self.database, expire_on_commit=False)
        self.engine = FakeEngine(self.store)
        self.scanner = FakeScanner()
        self.mailbox = FakeMailbox()
        self.queued: list[tuple[str, int]] = []
        secrets = tmp / "secrets"
        secrets.mkdir()
        (secrets / "imap_home").write_text("not-a-real-password\n")
        pipeline = Context(
            records=SqlRecords(self.sessions),
            paths=StorePaths(self.store),
            engine=self.engine,
            gotenberg=cast("Any", None),
            docling=None,
            max_pages=100,
            tokenizer=cast("Any", None),
            embedder=cast("Any", None),
            catalogue=cast("Any", None),
            enqueue=lambda stage, blob_id, delay_s=0: self.queued.append((stage, blob_id)),
        )
        self.ingest = IngestContext(
            pipeline=pipeline,
            sessions=self.sessions,
            scanner=self.scanner,
            mailbox=self.mailbox.open,
            slot=lambda name, *, hold_s: contextlib.nullcontext(),
            enqueue_source=lambda source_id: None,
            libraries_config=tmp / "libraries.yaml",
            mail_config=tmp / "mail.yaml",
            backfill_per_hour=6000,
            secrets_dir=secrets,
            now=lambda: NOW,
        )
        with self.database.begin() as connection:
            owner = connection.execute(
                insert(Person)
                .values(subject="local:ann", display_name="Ann", role="member")
                .returning(Person.id)
            ).scalar_one()
            family = select(Team.id).where(Team.key == "family").scalar_subquery()
            connection.execute(insert(TeamMember).values(team_id=family, person_id=owner))

    def rows(self, sql: str) -> list[Any]:
        with self.database.connect() as connection:
            return [tuple(row) for row in connection.execute(text(sql))]
