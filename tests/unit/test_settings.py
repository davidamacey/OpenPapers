"""Settings: what is required, what empty means, and where secrets come from."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from openpapers.settings import Settings


def test_missing_store_dir_fails() -> None:
    with pytest.raises(ValidationError) as caught:
        Settings()
    assert [error["loc"] for error in caught.value.errors()] == [("store_dir",)]


def test_store_dir_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENPAPERS_STORE_DIR", str(tmp_path))

    settings = Settings()

    assert settings.store_dir == tmp_path
    assert settings.auth == "local"
    assert settings.max_upload_mb == 512
    assert settings.db_password is None


@pytest.mark.parametrize("name", ["docling_url", "tika_url"])
def test_an_empty_address_switches_the_service_off(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str
) -> None:
    monkeypatch.setenv(f"OPENPAPERS_{name.upper()}", "")

    assert getattr(Settings(store_dir=tmp_path), name) == ""


def test_secrets_are_read_from_files_with_bare_names(tmp_path: Path) -> None:
    (tmp_path / "db_password").write_text("s3cret-value\n", encoding="utf-8")

    settings = Settings(store_dir=tmp_path, _secrets_dir=tmp_path)

    assert settings.db_password is not None
    assert settings.db_password.get_secret_value() == "s3cret-value"
    assert "s3cret-value" not in repr(settings)


def test_an_unknown_auth_mode_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(store_dir=tmp_path, auth="none")
