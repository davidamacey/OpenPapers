"""E-mail in: rules file a message and, through the pipeline, its attachments."""

from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path

import pytest
from sources_fakes import Sources

from openpapers.clients.engine_models import StoreOutput
from openpapers.pipeline.stages import analyze, mail, scan

CONFIG = """
accounts:
  - name: Household
    owner: ann
    host: imap.example.com
    username: ann@example.com
    secret: imap_home
    rules:
      - from: billing@example.com
        tags: [invoices]
        visibility: family
      - subject: invoice
        tags: [money]
"""


@pytest.fixture
def world(tmp_path: Path) -> Sources:
    made = Sources(tmp_path)
    made.ingest.mail_config.write_text(CONFIG)
    scan.declare(made.ingest)
    return made


def message(sender: str, subject: str) -> bytes:
    made = EmailMessage()
    made["From"] = f"Sender <{sender}>"
    made["Subject"] = subject
    made.set_content(f"{sender} {subject}")
    return made.as_bytes()


def poll(world: Sources) -> None:
    mail.poll_all(world.ingest)


def tags(world: Sources, title: str) -> list[str]:
    found = world.rows(
        "SELECT t.name FROM tag t JOIN document_tag d ON d.tag_id = t.id "
        f"JOIN document e ON e.id = d.document_id WHERE e.title = '{title}' ORDER BY t.name"
    )
    return [name for (name,) in found]


def test_a_rule_tags_and_files_an_attachment(world: Sources) -> None:
    world.engine.attach("bill.pdf", b"the bill")
    world.mailbox.messages = [(7, message("billing@example.com", "Your Invoice"))]
    poll(world)
    ((blob_id,),) = world.rows("SELECT current_blob_id FROM document")
    facts = world.ingest.pipeline.records.blob(blob_id)
    assert facts is not None

    analyze.unpack_email(world.ingest.pipeline, facts)

    assert tags(world, "bill.pdf") == ["invoices", "money"]
    assert world.rows("SELECT visibility, parent_id FROM document WHERE title = 'bill.pdf'") == [
        ("family", 1)
    ]
    assert world.rows("SELECT count(*) FROM doc_reader WHERE document_id = 2") == [(1,)]


def test_only_matching_messages_are_filed_and_each_only_once(world: Sources) -> None:
    world.mailbox.messages = [
        (1, message("news@example.org", "Hello")),
        (2, message("BILLING@example.com", "Statement")),
    ]

    poll(world)
    poll(world)

    assert world.rows("SELECT title, visibility FROM document") == [("Statement", "family")]
    assert world.rows("SELECT last_uid, uid_validity FROM mail_account") == [(2, 1)]


def test_a_folder_that_was_made_anew_files_nothing_twice(world: Sources) -> None:
    world.mailbox.messages = [(5, message("billing@example.com", "One"))]
    poll(world)
    world.mailbox.validity = 2

    poll(world)

    assert world.rows("SELECT count(*) FROM document") == [(1,)]


def test_the_password_comes_from_the_secret_file_only(world: Sources) -> None:
    poll(world)

    (server,) = world.mailbox.servers
    assert server.password.get_secret_value() == "not-a-real-password"
    assert "not-a-real-password" not in repr(server)
    assert "not-a-real-password" not in str(world.rows("SELECT * FROM mail_account"))


def test_a_missing_secret_is_recorded_on_the_source(world: Sources) -> None:
    (world.ingest.secrets_dir / "imap_home").unlink()

    poll(world)

    assert world.rows("SELECT scan_state FROM source WHERE kind = 'mail'") == [
        ("mail_secret_missing",)
    ]


def test_an_account_may_not_name_another_secret(world: Sources) -> None:
    world.ingest.mail_config.write_text(CONFIG.replace("secret: imap_home", "secret: db_password"))
    before = world.rows("SELECT secret_name FROM mail_account")

    scan.declare(world.ingest)

    assert world.rows("SELECT secret_name FROM mail_account") == before


def test_a_message_is_stored_again_when_a_purge_deleted_the_copy_before_its_row(
    world: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.mailbox.messages = [(1, message("billing@example.com", "Again"))]
    store = world.engine.store
    copies: list[Path] = []

    def store_then_purge_once(path: Path) -> StoreOutput:
        stored = store(path)
        copies.append(world.ingest.pipeline.paths.blob(stored.sha256))
        if len(copies) == 1:
            copies[0].unlink()
        return stored

    monkeypatch.setattr(world.engine, "store", store_then_purge_once)

    poll(world)

    assert world.rows("SELECT count(*) FROM document") == [(1,)]
    assert copies[0].is_file()


def test_an_attachment_whose_original_was_deleted_is_unpacked_again(world: Sources) -> None:
    sha256 = world.engine.attach("bill.pdf", b"the bill")
    world.mailbox.messages = [(7, message("billing@example.com", "Your Invoice"))]
    poll(world)
    ((blob_id,),) = world.rows("SELECT current_blob_id FROM document")
    facts = world.ingest.pipeline.records.blob(blob_id)
    assert facts is not None
    analyze.unpack_email(world.ingest.pipeline, facts)
    part = world.ingest.pipeline.paths.blob(sha256)
    # The attachment's document was purged while the e-mail stayed; then the e-mail came again.
    part.unlink()

    analyze.link_attachments(world.ingest.pipeline, facts)

    assert part.read_bytes() == b"the bill"
