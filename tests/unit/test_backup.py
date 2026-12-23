"""The nightly database dump: what pg_dump is given, what is kept, and what is logged."""

from __future__ import annotations

import logging
import stat
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from openpapers.clients.process import Finished
from openpapers.pipeline import backup
from openpapers.settings import Settings


class PgDump:
    """Stands in for ``pg_dump``: writes the file it is asked for."""

    def __init__(self, returncode: int = 0) -> None:
        self.returncode = returncode
        self.argv: list[str] = []
        self.env: dict[str, str] = {}

    def __call__(
        self,
        argv: Sequence[str],
        *,
        timeout_s: float,
        env: Mapping[str, str] | None = None,
    ) -> Finished:
        self.argv, self.env = list(argv), dict(env or {})
        target = Path(next(a for a in argv if a.startswith("--file=")).removeprefix("--file="))
        target.write_bytes(b"PGDMP secret row")
        return Finished(self.returncode, b"")


def _settings(tmp_path: Path) -> Settings:
    (tmp_path / "store").mkdir()
    (tmp_path / "backups").mkdir()
    return Settings(store_dir=tmp_path / "store", db_password="hunter2-pass")


def _dumps(tmp_path: Path) -> list[str]:
    return sorted(p.name for p in (tmp_path / "backups").iterdir())


def test_a_dump_is_written_beside_the_store_readable_by_its_owner_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pg_dump = PgDump()
    monkeypatch.setattr(backup, "run_bounded", pg_dump)

    backup.backup_database(_settings(tmp_path))

    [name] = _dumps(tmp_path)
    assert name.startswith("openpapers-")
    assert name.endswith(".dump")
    assert stat.S_IMODE((tmp_path / "backups" / name).stat().st_mode) == 0o600
    assert pg_dump.argv[0] == "pg_dump"
    assert "--format=custom" in pg_dump.argv
    assert pg_dump.env["PGPASSWORD"] == "hunter2-pass"
    assert not any("hunter2" in a for a in pg_dump.argv)


def test_the_newest_fourteen_dumps_are_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(backup, "run_bounded", PgDump())
    settings = _settings(tmp_path)
    old = [f"openpapers-202001{day:02d}T020000Z.dump" for day in range(1, 21)]
    for name in [*old, "notes.txt"]:
        (tmp_path / "backups" / name).write_bytes(b"x")

    backup.backup_database(settings)

    kept = _dumps(tmp_path)
    assert kept.count("notes.txt") == 1
    assert len(kept) == backup.KEEP + 1
    assert old[6] not in kept
    assert old[7] in kept


def test_a_failed_dump_keeps_the_older_ones_and_logs_no_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(backup, "run_bounded", PgDump(returncode=1))
    settings = _settings(tmp_path)
    old = [f"openpapers-202001{day:02d}T020000Z.dump" for day in range(1, 21)]
    for name in old:
        (tmp_path / "backups" / name).write_bytes(b"x")

    with caplog.at_level(logging.INFO), pytest.raises(backup.BackupError):
        backup.backup_database(settings)

    assert _dumps(tmp_path) == old
    assert "secret row" not in caplog.text
    assert "hunter2" not in caplog.text


def test_a_missing_backup_folder_is_an_error_and_is_not_made(tmp_path: Path) -> None:
    (tmp_path / "store").mkdir()
    settings = Settings(store_dir=tmp_path / "store")

    with pytest.raises(backup.BackupError):
        backup.backup_database(settings)

    assert not (tmp_path / "backups").exists()
