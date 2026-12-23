"""Local sign-in, sessions and the limits on attempts."""

from __future__ import annotations

import pytest
from api_harness import PASSWORD, Harness
from fastapi.testclient import TestClient
from sqlalchemy import text

from openpapers.errors import PapersError
from openpapers.schemas.session import Role
from openpapers.services.people import NewAccount, create_account


def test_a_session_lives_until_sign_out(harness: Harness, client: TestClient) -> None:
    harness.person("ann", "admin")
    headers = harness.sign_in(client, "ann")

    me = client.get("/v1/me", headers=headers)
    assert (me.json()["name"], me.json()["role"]) == ("Ann", "admin")
    assert client.delete("/v1/session", headers=headers).status_code == 204
    assert client.get("/v1/me", headers=headers).status_code == 401


def test_redis_holds_no_token(harness: Harness, client: TestClient) -> None:
    harness.person("ann")
    token = harness.sign_in(client, "ann")["authorization"].removeprefix("Bearer ")

    assert token not in " ".join([*harness.redis.values, *harness.redis.values.values()])


def test_a_wrong_password_and_an_unknown_name_answer_alike(
    harness: Harness, client: TestClient
) -> None:
    harness.person("ann")
    answers = [
        client.post("/v1/session", json={"login": login, "password": "wrong"})
        for login in ("ann", "nobody")
    ]

    assert {(a.status_code, a.text) for a in answers} == {
        (401, answers[0].text),
    }
    assert answers[0].json()["code"] == "signin_failed"


def test_a_disabled_account_loses_its_session(harness: Harness, client: TestClient) -> None:
    harness.person("ann")
    headers = harness.sign_in(client, "ann")
    with harness.engine.begin() as connection:
        connection.execute(text("UPDATE person SET disabled_at = CURRENT_TIMESTAMP"))

    assert client.get("/v1/me", headers=headers).status_code == 401
    again = client.post("/v1/session", json={"login": "ann", "password": PASSWORD})
    assert again.status_code == 401


def test_the_sixth_attempt_in_a_minute_waits(harness: Harness, client: TestClient) -> None:
    attempts = [
        client.post("/v1/session", json={"login": "ann", "password": "wrong"}) for _ in range(6)
    ]

    assert [a.status_code for a in attempts] == [401] * 5 + [429]
    assert int(attempts[-1].headers["retry-after"]) >= 1


def test_a_refused_request_quotes_nothing_it_was_sent(harness: Harness, client: TestClient) -> None:
    answer = client.post("/v1/session", json={"login": "ann", "password": "s" * 300})

    assert answer.status_code == 400
    assert "sss" not in answer.text


def test_readyz_answers_ok_when_everything_does(harness: Harness, client: TestClient) -> None:
    assert client.get("/readyz").json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("role", "readable"),
    [("member", ["family", "household"]), ("child", ["household"])],
)
async def test_a_new_account_reads_what_its_team_may(
    harness: Harness, client: TestClient, role: Role, readable: list[str]
) -> None:
    owner, _ = harness.person("ann")
    for visibility in ("private", "family", "household"):
        harness.document(owner, visibility=visibility, content=visibility.encode())

    async with harness.resources.sessions_db() as db:
        await create_account(db, NewAccount(" Bob ", "Bob", role), PASSWORD)

    headers = harness.sign_in(client, "bob")
    cards = client.get("/v1/documents", headers=headers).json()["items"]
    assert sorted(card["visibility"] for card in cards) == readable


async def test_a_taken_name_is_refused(harness: Harness) -> None:
    harness.person("bob")

    async with harness.resources.sessions_db() as db:
        with pytest.raises(PapersError) as caught:
            await create_account(db, NewAccount("BOB", "Bob", "member"), PASSWORD)

    assert caught.value.code == "duplicate"


def test_readyz_is_503_without_the_store(harness: Harness, client: TestClient) -> None:
    harness.settings.store_dir = harness.settings.store_dir / "missing"

    answer = client.get("/readyz")

    assert (answer.status_code, answer.json()["code"]) == (503, "not_ready")
