"""``/v1/household-settings``: everybody may read what the purge does; only an admin changes it."""

from __future__ import annotations

import logging

import pytest
from api_harness import Harness
from fastapi.testclient import TestClient

PATH = "/v1/household-settings"


def test_originals_are_kept_until_an_admin_says_otherwise(
    harness: Harness, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    harness.person("root", "admin")
    root_is = harness.sign_in(client, "root")
    assert client.get(PATH, headers=root_is).json() == {"purge_originals": False}

    for wanted in (True, False):
        with caplog.at_level(logging.INFO, logger="openpapers"):
            answer = client.put(PATH, json={"purge_originals": wanted}, headers=root_is)

        assert answer.status_code == 200, answer.text
        assert answer.json() == {"purge_originals": wanted}
        assert client.get(PATH, headers=root_is).json() == {"purge_originals": wanted}
    assert harness.rows("SELECT count(*) FROM household_setting")[0][0] == 1
    changes = [r.getMessage() for r in caplog.records if "household" in r.getMessage()]
    assert changes == ["the household settings were changed"] * 2


@pytest.mark.parametrize(("role", "team"), [("member", "family"), ("child", "kids")])
def test_a_member_or_child_reads_the_setting_and_cannot_change_it(
    harness: Harness, client: TestClient, role: str, team: str
) -> None:
    harness.person("eve", role, team=team)
    eve_is = harness.sign_in(client, "eve")

    refused = client.put(PATH, json={"purge_originals": True}, headers=eve_is)

    assert refused.status_code == 403, refused.text
    assert client.get(PATH, headers=eve_is).json() == {"purge_originals": False}
    assert harness.rows("SELECT count(*) FROM household_setting")[0][0] == 0


def test_the_setting_is_closed_to_who_is_not_signed_in(client: TestClient) -> None:
    assert client.get(PATH).status_code == 401
    assert client.put(PATH, json={"purge_originals": True}).status_code == 401


@pytest.mark.parametrize(
    "body", [{}, {"purge_originals": "yes"}, {"purge_originals": 1}, {"purge_originals": None}]
)
def test_only_a_plain_true_or_false_changes_it(
    harness: Harness, client: TestClient, body: dict[str, object]
) -> None:
    harness.person("root", "admin")
    root_is = harness.sign_in(client, "root")

    answer = client.put(PATH, json=body, headers=root_is)

    assert answer.status_code == 400, answer.text
    assert client.get(PATH, headers=root_is).json() == {"purge_originals": False}
