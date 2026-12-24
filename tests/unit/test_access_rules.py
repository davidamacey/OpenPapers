"""Who may read what: ``doc_reader`` after each change, and 404 outside it."""

from __future__ import annotations

import asyncio

import pytest
from api_harness import PASSWORD, Harness
from fastapi.testclient import TestClient
from sqlalchemy import insert, text

from openpapers.db.models import Share, ShareLink
from openpapers.schemas.session import Role
from openpapers.services.people import NewAccount, create_account


def readers(harness: Harness, document: int) -> set[str]:
    found = harness.rows(
        "SELECT p.display_name FROM doc_reader r JOIN person p ON p.id = r.person_id "
        "WHERE r.document_id = :d",
        d=document,
    )
    return {row[0].lower() for row in found}


@pytest.fixture
def household(harness: Harness) -> dict[str, int]:
    return {
        "ann": harness.person("ann")[0],
        "bob": harness.person("bob")[0],
        "kim": harness.person("kim", "child", team="kids")[0],
        "guest": harness.person("guest", team=None)[0],
    }


@pytest.mark.parametrize(
    ("visibility", "expected"),
    [
        ("private", {"ann"}),
        ("family", {"ann", "bob"}),
        ("household", {"ann", "bob", "kim"}),
    ],
)
def test_visibility_decides_the_readers(
    harness: Harness, household: dict[str, int], visibility: str, expected: set[str]
) -> None:
    document, _ = harness.document(household["ann"], visibility=visibility)

    assert readers(harness, document) == expected


def test_family_then_household_then_private_leaves_no_old_reader(
    harness: Harness, household: dict[str, int]
) -> None:
    document, _ = harness.document(household["ann"], visibility="family")
    for visibility, expected in (
        ("household", {"ann", "bob", "kim"}),
        ("private", {"ann"}),
    ):
        with harness.engine.begin() as connection:
            connection.execute(text("UPDATE document SET visibility = :v"), {"v": visibility})
        harness.recompute(document)

        assert readers(harness, document) == expected


def test_a_share_adds_a_person_and_a_team(harness: Harness, household: dict[str, int]) -> None:
    document, _ = harness.document(household["ann"])
    with harness.engine.begin() as connection:
        connection.execute(
            insert(Share).values(
                document_id=document, person_id=household["guest"], permission="view"
            )
        )
        connection.execute(insert(Share).values(document_id=document, team_id=2, permission="view"))
    harness.recompute(document)

    assert readers(harness, document) == {"ann", "guest", "kim"}


OUTSIDE = [
    ("GET", "", None),
    ("GET", "/file", None),
    ("GET", "/file?variant=view", None),
    ("GET", "/pages", None),
    ("GET", "/pages/1/image", None),
    ("GET", "/versions", None),
    ("GET", "/activity", None),
    ("POST", "/links", {}),
    ("GET", "/shares", None),
    ("GET", "/events", None),
    ("PATCH", "", {"title": "mine now"}),
    ("DELETE", "", None),
    ("POST", "/restore", None),
    ("POST", "/reprocess", None),
    ("POST", "/shares", {"team": "kids"}),
    ("DELETE", "/shares?team=kids", None),
    ("POST", "/versions", None),
]


@pytest.mark.parametrize("request_", OUTSIDE, ids=[f"{m} {t}" for m, t, _ in OUTSIDE])
def test_a_document_outside_access_answers_404(
    harness: Harness,
    client: TestClient,
    household: dict[str, int],
    request_: tuple[str, str, dict[str, str] | None],
) -> None:
    method, tail, body = request_
    _, public_id = harness.document(household["ann"], pages=1)
    headers = harness.sign_in(client, "bob")

    answer = client.request(method, f"/v1/documents/{public_id}{tail}", headers=headers, json=body)

    assert answer.status_code == 404, answer.text
    assert answer.json()["code"] == "not_found"


def test_the_library_of_a_child_never_holds_anothers_private_document(
    harness: Harness, client: TestClient, household: dict[str, int]
) -> None:
    harness.document(household["ann"], content=b"%PDF private")
    harness.document(household["ann"], visibility="family", content=b"%PDF family")
    harness.document(household["ann"], visibility="household", content=b"%PDF household")
    headers = harness.sign_in(client, "kim")

    cards = client.get("/v1/documents", headers=headers).json()["items"]

    assert [card["visibility"] for card in cards] == ["household"]


def test_narrowing_the_visibility_revokes_the_links_and_widening_does_not(
    harness: Harness, client: TestClient, household: dict[str, int]
) -> None:
    document, public_id = harness.document(household["ann"], visibility="family")
    with harness.engine.begin() as connection:
        connection.execute(
            insert(ShareLink).values(
                document_id=document,
                token_sha256=b"t",
                expires_at=text("CURRENT_TIMESTAMP"),
                created_by=household["ann"],
            )
        )
    headers = harness.sign_in(client, "ann")

    for visibility, revoked in (("household", False), ("private", True)):
        answer = client.patch(
            f"/v1/documents/{public_id}", headers=headers, json={"visibility": visibility}
        )

        assert answer.status_code == 200, answer.text
        assert (harness.rows("SELECT revoked_at FROM share_link")[0][0] is not None) is revoked
        assert readers(harness, document) == ({"ann"} if revoked else {"ann", "bob", "kim"})


def test_an_edit_share_changes_the_title_but_not_the_audience(
    harness: Harness, client: TestClient, household: dict[str, int]
) -> None:
    document, public_id = harness.document(household["ann"])
    with harness.engine.begin() as connection:
        connection.execute(
            insert(Share).values(
                document_id=document, person_id=household["bob"], permission="edit"
            )
        )
    harness.recompute(document)
    headers = harness.sign_in(client, "bob")
    path = f"/v1/documents/{public_id}"

    assert client.patch(path, headers=headers, json={"title": "Lease"}).status_code == 200
    assert client.patch(path, headers=headers, json={"visibility": "family"}).status_code == 403
    assert client.delete(path, headers=headers).status_code == 403
    assert client.post(f"{path}/shares", headers=headers, json={"team": "kids"}).status_code == 403


@pytest.mark.parametrize(("role", "team_id"), [("member", 1), ("child", 2)])
def test_a_new_team_member_reads_what_is_shared_with_the_team(
    harness: Harness, household: dict[str, int], role: Role, team_id: int
) -> None:
    mail, _ = harness.document(household["ann"], content=b"Subject: visit")
    attachment, _ = harness.document(household["ann"], content=b"%PDF attachment")
    other, _ = harness.document(household["ann"], content=b"%PDF not shared")
    with harness.engine.begin() as connection:
        connection.execute(
            text("UPDATE document SET parent_id = :p WHERE id = :c"),
            {"p": mail, "c": attachment},
        )
        connection.execute(
            insert(Share).values(document_id=mail, team_id=team_id, permission="view")
        )

    async def join() -> None:
        async with harness.resources.sessions_db() as db:
            await create_account(db, NewAccount("new", "New", role), PASSWORD)

    asyncio.run(join())

    assert "new" in readers(harness, mail)
    assert "new" in readers(harness, attachment)
    assert "new" not in readers(harness, other)
