"""``scripts/make_service_token.py``: the token goes into the caller's file and nowhere else."""

from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import stat
from pathlib import Path
from types import ModuleType

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient
from service_setup import bearer

ROOT = Path(__file__).resolve().parents[2]
WHOAMI = "/v1/service/whoami"


def _script() -> ModuleType:
    path = ROOT / "scripts" / "make_service_token.py"
    spec = importlib.util.spec_from_file_location("make_service_token", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Admin:
    """Somebody at the server's shell."""

    def __init__(self, harness: Harness, folder: Path) -> None:
        self.harness = harness
        self.script = _script()
        self.out = folder / "hearth.value"

    def __call__(self, *argv: str) -> int:
        arguments = self.script.parse(list(argv))

        async def run() -> None:
            async with self.harness.resources.sessions_db() as db:
                await self.script.run(arguments, db)

        try:
            asyncio.run(run())
        except self.script.PapersError:
            return 1
        return 0

    def create(self, *more: str) -> str:
        assert self("create", "hearth", "--out", str(self.out), *more) == 0
        return self.out.read_text().strip()


@pytest.fixture
def admin(harness: Harness, tmp_path: Path) -> Admin:
    return Admin(harness, tmp_path)


def status(client: TestClient, value: str) -> int:
    return client.get(WHOAMI, headers=bearer(value)).status_code


def test_a_new_token_is_written_for_its_owner_alone(
    admin: Admin, client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    value = admin.create()

    printed = capsys.readouterr()
    assert value.startswith("opst_")
    assert len(value) == 48
    assert value not in printed.out + printed.err
    assert stat.S_IMODE(admin.out.stat().st_mode) == 0o600
    assert status(client, value) == 200
    stored = admin.harness.rows("SELECT token_sha256, scopes, expires_at FROM service_token")[0]
    assert bytes(stored[0]) == hashlib.sha256(value.encode()).digest()
    assert stored[1] == '["search:read", "docs:read"]'
    assert value not in str(admin.harness.rows("SELECT action, detail FROM audit_event"))


def test_create_never_overwrites(admin: Admin) -> None:
    admin.out.write_text("something of the admin's")

    assert admin("create", "hearth", "--out", str(admin.out)) == 1
    assert admin.out.read_text() == "something of the admin's"
    assert admin.harness.rows("SELECT count(*) FROM service_token")[0][0] == 0


@pytest.mark.parametrize(
    "more", [("--days", "366"), ("--days", "0"), ("--scope", "documents:write")]
)
def test_a_token_outside_the_rules_is_not_made(admin: Admin, more: tuple[str, str]) -> None:
    assert admin("create", "hearth", "--out", str(admin.out), *more) == 1
    assert list(admin.out.parent.glob("hearth*")) == []


def test_an_unknown_principal_needs_its_scopes_named(admin: Admin) -> None:
    assert admin("create", "scanner", "--out", str(admin.out)) == 1
    assert admin("create", "scanner", "--out", str(admin.out), "--scope", "docs:read") == 0


def test_rotating_keeps_the_old_token_for_the_grace_time(admin: Admin, client: TestClient) -> None:
    old = admin.create()

    assert admin("rotate", "hearth", "--out", str(admin.out)) == 0
    new = admin.out.read_text().strip()

    assert new != old
    assert (status(client, old), status(client, new)) == (200, 200)
    ends = admin.harness.rows("SELECT expires_at FROM service_token ORDER BY id")
    assert ends[0][0] < ends[1][0]


def test_rotating_at_once_ends_the_old_token(admin: Admin, client: TestClient) -> None:
    old = admin.create()

    assert admin("rotate", "hearth", "--out", str(admin.out), "--grace-hours", "0") == 0

    assert status(client, old) == 401
    assert status(client, admin.out.read_text().strip()) == 200


def test_revoking_stops_the_next_request(admin: Admin, client: TestClient) -> None:
    value = admin.create()

    assert admin("revoke", "hearth") == 0

    assert status(client, value) == 401


def test_grants_are_given_listed_and_taken_back(
    admin: Admin, client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    value = admin.create()
    _, ann = admin.harness.person("ann")

    assert admin("people") == 0
    assert f"{ann}  local:ann  Ann" in capsys.readouterr().out
    assert admin("grant", "hearth", str(ann)) == 0
    granted = client.get(WHOAMI, headers=bearer(value)).json()["people"]
    assert admin("ungrant", "hearth", str(ann)) == 0

    assert granted == [{"id": str(ann), "display_name": "Ann"}]
    assert client.get(WHOAMI, headers=bearer(value)).json()["people"] == []
    actions = admin.harness.rows("SELECT action FROM audit_event ORDER BY id")
    assert [row[0] for row in actions] == [
        "principal_create",
        "token_create",
        "grant_add",
        "grant_remove",
    ]
    assert admin("list") == 0
    listed = capsys.readouterr().out
    assert "hearth  token 1  live  search:read,docs:read" in listed
    assert value not in listed
