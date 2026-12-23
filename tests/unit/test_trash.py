"""The trash: what it lists, and what is left of a document 30 days later."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from uuid import UUID

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from openpapers.pipeline import maintenance
from openpapers.pipeline.context import Context
from openpapers.pipeline.paths import StorePaths
from openpapers.pipeline.records import SqlRecords
from openpapers.repos import household, shares


def test_the_trash_lists_what_the_person_may_restore(harness: Harness, client: TestClient) -> None:
    ann, _ = harness.person("ann")
    harness.person("bob")
    harness.person("root", "admin")
    _, gone = harness.document(ann, visibility="family", content=b"%PDF one")
    _, kept = harness.document(ann, visibility="family", content=b"%PDF two")
    ann_is, bob_is, root_is = (harness.sign_in(client, name) for name in ("ann", "bob", "root"))
    assert client.delete(f"/v1/documents/{gone}", headers=ann_is).status_code == 204

    def listed(headers: dict[str, str], scope: str) -> list[str]:
        answer = client.get(f"/v1/documents?scope={scope}", headers=headers)
        assert answer.status_code == 200, answer.text
        return [card["id"] for card in answer.json()["items"]]

    assert listed(ann_is, "trash") == [str(gone)]
    assert listed(root_is, "trash") == [str(gone)]
    assert listed(bob_is, "trash") == []
    assert listed(ann_is, "all") == [str(kept)]


class Store:
    """Ann's documents with derived files, and the worker's purge."""

    def __init__(self, harness: Harness) -> None:
        self.harness = harness
        self.ann, _ = harness.person("ann")
        self.bob, _ = harness.person("bob", team=None)

    def document(self, content: bytes, *, trashed_days: int | None = None) -> tuple[int, UUID]:
        key, public_id = self.harness.document(self.ann, content=content, pages=1)
        self.derived(content).mkdir(parents=True, exist_ok=True)
        (self.derived(content) / "view.pdf").write_bytes(b"view")
        if trashed_days is not None:
            self.trash(key, trashed_days)
        return key, public_id

    def delete_originals(self) -> None:
        with Session(self.harness.engine) as session, session.begin():
            household.set_purge_originals(session, True, self.ann)

    def trash(self, key: int, days: int) -> None:
        then = (datetime.now(UTC) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S.%f")
        self.run("UPDATE document SET deleted_at = :then WHERE id = :key", then=then, key=key)

    def run(self, sql: str, **values: object) -> None:
        with self.harness.engine.begin() as connection:
            connection.execute(text(sql), values)

    def derived(self, content: bytes) -> Path:
        name = hashlib.sha256(content).hexdigest()
        return self.harness.settings.store_dir / "derived" / name / "r1"

    def original(self, content: bytes) -> Path:
        name = hashlib.sha256(content).hexdigest()
        blobs = self.harness.settings.store_dir / "blobs" / "sha256"
        return blobs / name[:2] / name[2:4] / name

    def purge(self) -> None:
        context = SimpleNamespace(
            records=SqlRecords(sessionmaker(self.harness.engine)),
            paths=StorePaths(self.harness.settings.store_dir),
        )
        maintenance.purge_trash(cast("Context", context))

    def count(self, table: str) -> int:
        return int(self.harness.rows(f"SELECT COUNT(*) FROM {table}")[0][0])


@pytest.fixture
def store(harness: Harness) -> Store:
    return Store(harness)


def test_after_thirty_days_a_document_and_what_was_made_from_it_are_gone(store: Store) -> None:
    store.document(b"%PDF old", trashed_days=31)
    store.document(b"%PDF recent", trashed_days=29)

    store.purge()

    assert store.count("document") == 1
    assert store.count("blob") == 1
    assert store.count("page") == 1
    assert store.count("document_version") == 1
    assert not store.derived(b"%PDF old").parent.exists()
    assert store.derived(b"%PDF recent").is_dir()
    # Originals are never changed (plan section 8).
    assert store.original(b"%PDF old").is_file()


def test_content_another_document_uses_is_kept(store: Store) -> None:
    for content in (b"%PDF twin", b"%PDF version", b"%PDF library"):
        store.document(content, trashed_days=31)
    store.document(b"%PDF twin")
    holder, _ = store.document(b"%PDF holder")
    store.run(
        "INSERT INTO document_version (public_id, document_id, blob_id, version_no, filename) "
        "SELECT x'0a', :d, b.id, 2, 'v' FROM blob b WHERE b.sha256 = :s",
        d=holder,
        s=hashlib.sha256(b"%PDF version").digest(),
    )
    store.run(
        "INSERT INTO library_file (source_id, rel_path, size_bytes, mtime, blob_id) "
        "SELECT 1, 'a.pdf', 1, '2020-01-01', b.id FROM blob b WHERE b.sha256 = :s",
        s=hashlib.sha256(b"%PDF library").digest(),
    )

    store.purge()

    assert store.count("document") == 2
    for content in (b"%PDF twin", b"%PDF version", b"%PDF library"):
        assert store.derived(content).is_dir(), content
    assert store.count("blob") == 4


def test_an_attachment_that_stays_loses_the_readers_it_had_through_the_email(
    store: Store,
) -> None:
    mail, _ = store.document(b"Subject: visit")
    attachment, _ = store.document(b"%PDF attachment")
    store.run("UPDATE document SET parent_id = :m WHERE id = :a", m=mail, a=attachment)
    store.run(
        "INSERT INTO share (document_id, person_id, permission) VALUES (:d, :p, 'view')",
        d=mail,
        p=store.bob,
    )
    store.harness.recompute(attachment)
    store.trash(mail, 31)

    store.purge()

    readers = store.harness.rows(
        "SELECT person_id FROM doc_reader WHERE document_id = :d", d=attachment
    )
    assert [row[0] for row in readers] == [store.ann]


@pytest.mark.parametrize("originals", [False, True], ids=["kept", "deleted"])
@pytest.mark.parametrize("target_is_there", [True, False], ids=["present", "gone"])
def test_the_purge_unlinks_a_link_into_a_library_and_never_follows_it(
    store: Store, tmp_path: Path, target_is_there: bool, originals: bool
) -> None:
    if originals:
        store.delete_originals()
    content = b"%PDF from a library"
    library = tmp_path / "library"
    library.mkdir()
    file = library / "deed.pdf"
    file.write_bytes(content)
    file.chmod(0o444)
    before = file.stat()
    store.document(content, trashed_days=31)
    # A library's blob is a link to the file in place; derived files may link there too.
    original = store.original(content)
    original.unlink()
    original.symlink_to(file)
    (store.derived(content) / "view.pdf").unlink()
    (store.derived(content) / "view.pdf").symlink_to(file)
    (store.derived(content) / "folder").symlink_to(library, target_is_directory=True)
    if not target_is_there:
        file.unlink()

    store.purge()

    assert not original.is_symlink()
    assert not store.derived(content).parent.exists()
    assert library.is_dir()
    if target_is_there:
        assert file.read_bytes() == content
        assert (file.stat().st_mode, file.stat().st_mtime_ns) == (
            before.st_mode,
            before.st_mtime_ns,
        )


@pytest.mark.parametrize("originals", [False, True], ids=["kept", "deleted"])
def test_a_link_into_a_library_stays_while_its_content_is_used(
    store: Store, tmp_path: Path, originals: bool
) -> None:
    if originals:
        store.delete_originals()
    content = b"%PDF twin from a library"
    file = tmp_path / "deed.pdf"
    file.write_bytes(content)
    store.document(content, trashed_days=31)
    store.document(content)
    store.original(content).unlink()
    store.original(content).symlink_to(file)

    store.purge()

    assert store.original(content).is_symlink()
    assert file.read_bytes() == content


def test_a_household_that_deletes_originals_loses_those_of_what_is_purged(store: Store) -> None:
    store.document(b"%PDF old", trashed_days=31)
    store.document(b"%PDF recent", trashed_days=29)
    store.delete_originals()

    store.purge()

    assert not store.original(b"%PDF old").exists()
    assert store.original(b"%PDF recent").is_file()
    # What held the content while it was deleted is not a row.
    assert store.count("blob") == 1


def test_turning_it_off_again_keeps_the_originals(store: Store) -> None:
    store.document(b"%PDF old", trashed_days=31)
    store.delete_originals()
    with Session(store.harness.engine) as session, session.begin():
        household.set_purge_originals(session, False, store.ann)

    store.purge()

    assert store.count("document") == 0
    assert store.original(b"%PDF old").is_file()


def test_an_original_something_else_still_holds_is_never_deleted(store: Store) -> None:
    contents = (b"%PDF twin", b"%PDF version", b"%PDF library", b"%PDF waiting")
    for content in contents:
        store.document(content, trashed_days=31)
    # Another person's document, itself in the trash but not due yet.
    other, _ = store.harness.document(store.bob, content=b"%PDF twin")
    store.trash(other, 2)
    holder, _ = store.document(b"%PDF holder")
    store.run(
        "INSERT INTO document_version (public_id, document_id, blob_id, version_no, filename) "
        "SELECT x'0a', :d, b.id, 2, 'v' FROM blob b WHERE b.sha256 = :s",
        d=holder,
        s=hashlib.sha256(b"%PDF version").digest(),
    )
    store.run(
        "INSERT INTO library_file (source_id, rel_path, size_bytes, mtime, blob_id) "
        "SELECT 1, 'a.pdf', 1, '2020-01-01', b.id FROM blob b WHERE b.sha256 = :s",
        s=hashlib.sha256(b"%PDF library").digest(),
    )
    # A library file the last scan read and nothing has brought in yet: a hash, no blob.
    store.run(
        "INSERT INTO library_file (source_id, rel_path, size_bytes, mtime, sha256, pending) "
        "VALUES (1, 'b.pdf', 1, '2020-01-01', :s, 1)",
        s=hashlib.sha256(b"%PDF waiting").digest(),
    )
    store.delete_originals()

    store.purge()

    for content in contents:
        assert store.original(content).is_file(), content


def test_the_original_of_an_attachment_that_stays_is_kept(store: Store) -> None:
    mail, _ = store.document(b"Subject: visit")
    attachment, _ = store.document(b"%PDF attachment")
    store.run("UPDATE document SET parent_id = :m WHERE id = :a", m=mail, a=attachment)
    store.trash(mail, 31)
    store.delete_originals()

    store.purge()

    assert not store.original(b"Subject: visit").exists()
    assert store.original(b"%PDF attachment").is_file()


def test_no_original_is_deleted_when_the_purge_does_not_commit(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    mail, _ = store.document(b"Subject: visit")
    attachment, _ = store.document(b"%PDF attachment")
    store.run("UPDATE document SET parent_id = :m WHERE id = :a", m=mail, a=attachment)
    store.trash(mail, 31)
    store.delete_originals()

    def fail(*_args: object) -> None:
        raise RuntimeError("the database went away")

    # The last step of the purge's transaction.
    monkeypatch.setattr(shares, "recompute_left_behind", fail)
    with pytest.raises(RuntimeError):
        store.purge()

    assert store.count("document") == 2
    assert store.original(b"Subject: visit").is_file()


def test_an_original_that_is_uploaded_again_before_it_is_deleted_is_kept(
    store: Store,
) -> None:
    content = b"%PDF twice"
    store.document(content, trashed_days=31)
    store.delete_originals()
    records = SqlRecords(sessionmaker(store.harness.engine))
    before = datetime.now(UTC) - timedelta(days=30)
    paths = StorePaths(store.harness.settings.store_dir)

    purged = records.purge_trash(before, 10, paths.remove_content)
    # Between the purge's commit and the removal somebody sends the same file.
    store.harness.document(store.bob, content=content)
    records.remove_originals(purged.contents, paths.remove_original)

    assert store.original(content).is_file()
    assert store.count("blob") == 1


def test_one_original_that_cannot_be_deleted_does_not_stop_the_others(
    store: Store, caplog: pytest.LogCaptureFixture
) -> None:
    stuck, gone = b"%PDF stuck", b"%PDF gone"
    for content in (stuck, gone):
        store.document(content, trashed_days=31)
    store.delete_originals()
    folder = store.original(stuck).parent
    folder.chmod(0o500)
    try:
        store.purge()
    finally:
        folder.chmod(0o700)

    assert store.original(stuck).is_file()
    assert not store.original(gone).exists()
    assert "a stored original could not be deleted: PermissionError" in caplog.messages
    assert store.original(stuck).name not in caplog.text
