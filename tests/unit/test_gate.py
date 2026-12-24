"""Sign-in through the gate (plan section 15.2): identity headers count only with the gate's
secret, and the groups they name decide the teams."""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from api_harness import PASSWORD, Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

GATE = "/v1/session/gate"
# Made up for the tests.
SHARED = "gate-test-value-0123456789abcdefghij"


class Gate:
    """An API behind the gate."""

    def __init__(self, store: Path, **settings: Any) -> None:
        self.file = store / "gate.value"
        self.file.write_text(SHARED + "\n")
        self.harness = Harness(store, auth="gate", gate_secret_file=self.file, **settings)


@pytest.fixture
def gate(tmp_path: Path) -> Gate:
    return Gate(tmp_path)


@pytest.fixture
def client(gate: Gate) -> Iterator[TestClient]:
    with TestClient(gate.harness.app) as started:
        yield started


def headers(
    user: str = "dana",
    *,
    groups: str = "Family",
    email: str = "dana@example.test",
    name: str | bytes = "Dana",
    value: str | None = SHARED,
) -> dict[str, Any]:
    made: dict[str, Any] = {
        "remote-user": user,
        "remote-email": email,
        "remote-name": name,
        "remote-groups": groups,
    }
    if value is not None:
        made["x-gate-secret"] = value
    return made


def sign_in(client: TestClient, **given: Any) -> dict[str, str]:
    answer = client.post(GATE, headers=headers(**given))
    assert answer.status_code == 200, answer.text
    return {"authorization": f"Bearer {answer.json()['token']}"}


def people(gate: Gate) -> list[tuple[str, str]]:
    return [tuple(row) for row in gate.harness.rows("SELECT subject, role FROM person ORDER BY id")]


def teams(gate: Gate, subject: str) -> list[str]:
    rows = gate.harness.rows(
        "SELECT t.key FROM team t JOIN team_member m ON m.team_id = t.id"
        " JOIN person p ON p.id = m.person_id WHERE p.subject = :s ORDER BY t.key",
        s=subject,
    )
    return [row[0] for row in rows]


@pytest.mark.parametrize("value", [None, "", "not the value", SHARED[:-1], SHARED + "x"])
def test_identity_headers_without_the_gate_secret_are_refused(
    gate: Gate, client: TestClient, value: str | None
) -> None:
    answer = client.post(GATE, headers=headers(value=value))

    assert (answer.status_code, answer.json()["code"]) == (403, "forbidden")
    assert people(gate) == []


def test_the_secret_is_compared_in_constant_time(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    compared: list[tuple[bytes, bytes]] = []
    real = hmac.compare_digest

    def keep(left: bytes, right: bytes) -> bool:
        compared.append((left, right))
        return real(left, right)

    monkeypatch.setattr("openpapers.auth.gate.hmac.compare_digest", keep)

    sign_in(client)

    assert (SHARED.encode(), SHARED.encode()) in compared


def test_no_user_is_not_signed_in(gate: Gate, client: TestClient) -> None:
    answer = client.post(GATE, headers={"x-gate-secret": SHARED, "remote-groups": "Admins"})

    assert (answer.status_code, answer.json()["code"]) == (401, "signin_required")
    assert people(gate) == []


def test_local_accounts_have_no_gate_route(tmp_path: Path) -> None:
    harness = Harness(tmp_path)
    with TestClient(harness.app) as local:
        answer = local.post(GATE, headers=headers())

    assert (answer.status_code, answer.json()["code"]) == (403, "forbidden")


def test_a_first_visit_makes_the_person(gate: Gate, client: TestClient) -> None:
    session = sign_in(client, name="Zoë Hartl".encode())
    me = client.get("/v1/me", headers=session).json()

    assert (me["name"], me["email"], me["role"]) == ("Zoë Hartl", "dana@example.test", "member")
    assert people(gate) == [("gate:dana", "member")]
    assert teams(gate, "gate:dana") == ["family"]


def test_a_second_visit_is_the_same_person(gate: Gate, client: TestClient) -> None:
    first = client.get("/v1/me", headers=sign_in(client)).json()["id"]
    second = client.get("/v1/me", headers=sign_in(client, name="Dana H")).json()

    assert (second["id"], second["name"]) == (first, "Dana H")
    assert len(people(gate)) == 1


@pytest.mark.parametrize(
    ("groups", "role", "in_teams"),
    [
        ("Family", "member", ["family"]),
        ("Family,Admins", "admin", ["family"]),
        ("Kids", "child", ["kids"]),
        ("Kids,Admins", "child", ["kids"]),
        ("Family, Kids", "member", ["family", "kids"]),
        ("Guests", "member", []),
        ("", "member", []),
    ],
)
def test_groups_become_teams_and_the_admin_role(
    gate: Gate, client: TestClient, groups: str, role: str, in_teams: list[str]
) -> None:
    sign_in(client, groups=groups)

    assert people(gate) == [("gate:dana", role)]
    assert teams(gate, "gate:dana") == in_teams


def test_what_a_person_reads_follows_their_groups(gate: Gate, client: TestClient) -> None:
    owner, _ = gate.harness.person("ann")
    _, document = gate.harness.document(owner, visibility="family")
    url = f"/v1/documents/{document}"

    session = sign_in(client)
    assert client.get(url, headers=session).status_code == 200

    session = sign_in(client, groups="Guests")
    assert client.get(url, headers=session).status_code == 404
    assert gate.harness.rows("SELECT count(*) FROM doc_reader")[0][0] == 1


def test_a_local_account_with_the_same_address_keeps_its_documents(
    gate: Gate, client: TestClient
) -> None:
    key, public_id = gate.harness.person("dana")
    with gate.harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE person SET email = 'Dana@Example.test' WHERE id = :p"), {"p": key}
        )
    _, document = gate.harness.document(key)

    session = sign_in(client)

    assert client.get("/v1/me", headers=session).json()["id"] == str(public_id)
    assert client.get(f"/v1/documents/{document}", headers=session).status_code == 200
    # The local password stays: the way back in when the gate is down.
    assert people(gate) == [("local:dana", "member")]
    assert gate.harness.rows("SELECT password_argon2 IS NOT NULL FROM person")[0][0] == 1


def test_an_address_somebody_else_holds_is_not_taken(gate: Gate, client: TestClient) -> None:
    sign_in(client, user="dana", email="dana@example.test")
    sign_in(client, user="eli", email="eli@example.test")

    session = sign_in(client, user="eli", email="dana@example.test")

    assert client.get("/v1/me", headers=session).json()["email"] == "eli@example.test"


def test_a_disabled_person_stays_out(gate: Gate, client: TestClient) -> None:
    sign_in(client)
    with gate.harness.engine.begin() as connection:
        connection.execute(text("UPDATE person SET disabled_at = CURRENT_TIMESTAMP"))

    answer = client.post(GATE, headers=headers())

    assert (answer.status_code, answer.json()["code"]) == (403, "forbidden")


def test_a_header_too_long_is_refused(gate: Gate, client: TestClient) -> None:
    answer = client.post(GATE, headers=headers(user="d" * 300))

    assert (answer.status_code, answer.json()["code"]) == (400, "bad_request")
    assert people(gate) == []


def test_the_local_password_sign_in_is_closed(gate: Gate, client: TestClient) -> None:
    gate.harness.person("ann")

    answer = client.post("/v1/session", json={"login": "ann", "password": PASSWORD})

    assert (answer.status_code, answer.json()["code"]) == (403, "forbidden")


def start(harness: Harness) -> None:
    with TestClient(harness.app):
        pass


@pytest.mark.parametrize(
    ("content", "problem"),
    [(None, "cannot be read"), ("", "at least 32"), ("x" * 31 + "\n", "at least 32")],
)
def test_the_api_does_not_start_with_a_bad_secret_file(
    tmp_path: Path, content: str | None, problem: str
) -> None:
    file = tmp_path / "gate.value"
    if content is not None:
        file.write_text(content)

    with pytest.raises(RuntimeError, match=problem):
        start(Harness(tmp_path, auth="gate", gate_secret_file=file))


@pytest.mark.parametrize("bind", ["0.0.0.0", "::", "server.home.test", ""])
def test_the_api_does_not_start_with_an_open_port(tmp_path: Path, bind: str) -> None:
    with pytest.raises(RuntimeError, match="loopback"):
        start(Gate(tmp_path, bind=bind).harness)


@pytest.mark.parametrize("bind", ["127.0.0.1", "::1", "localhost"])
def test_the_api_starts_on_loopback(tmp_path: Path, bind: str) -> None:
    app = Gate(tmp_path, bind=bind).harness.app
    with TestClient(app):
        assert app.state.gate_secret == SHARED


def test_two_first_visits_at_once_make_one_person(
    gate: Gate, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_in(client)

    async def not_there_yet(*_: object) -> None:
        return None

    monkeypatch.setattr("openpapers.auth.gate._known", not_there_yet)
    session = sign_in(client, email="dana.h@example.test")

    assert client.get("/v1/me", headers=session).status_code == 200
    assert people(gate) == [("gate:dana", "member")]
