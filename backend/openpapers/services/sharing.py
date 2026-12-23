"""Shares of a document; every change recomputes who may read it."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import bad_request, forbidden, not_found
from ..repos import audit, documents, people, shares
from ..schemas.common import PersonRef
from ..schemas.shares import Share, ShareIn, ShareList, TeamKey
from .documents import can_edit, can_manage, readable
from .people import Actor


async def _answer(db: AsyncSession, document_id: int) -> ShareList:
    return ShareList(
        items=[
            Share(
                person=None
                if row.person_public_id is None
                else PersonRef(id=row.person_public_id, name=row.display_name),
                team=row.team,
                permission=row.permission,
                created_at=row.created_at,
            )
            for row in await shares.list_for(db, document_id)
        ],
        people=[
            PersonRef(id=row.public_id, name=row.display_name) for row in await people.active(db)
        ],
    )


async def list_shares(db: AsyncSession, actor: Actor, public_id: UUID) -> ShareList:
    """Who it is shared with; for who may edit it."""
    row = await readable(db, actor, public_id)
    if not can_edit(row, actor):
        raise forbidden()
    return await _answer(db, row.id)


async def _grantee(
    db: AsyncSession, person_id: UUID | None, team: TeamKey | None
) -> tuple[int | None, int | None]:
    """The keys of exactly one grantee."""
    if person_id is not None and team is None:
        person = await people.by_public_id(db, person_id)
        if person is None:
            raise bad_request("That person cannot be shared with.")
        return person.id, None
    if team is not None and person_id is None:
        return None, await people.team_id(db, team)
    raise bad_request("Name one person or one team.")


async def add_share(db: AsyncSession, actor: Actor, public_id: UUID, body: ShareIn) -> ShareList:
    """Share with a person or a team, or change what they may do."""
    row = await readable(db, actor, public_id, lock=True)
    if not can_manage(row, actor):
        raise forbidden()
    person_id, team_id = await _grantee(db, body.person_id, body.team)
    if person_id == row.owner_id:
        raise bad_request("That person cannot be shared with.")
    await shares.put(db, row.id, shares.Grant(person_id, team_id, body.permission, actor.id))
    await shares.recompute_readers(db, [row.id])
    await documents.change(db, row.id)
    await documents.change_attachments(db, row.id)
    await audit.record(db, "share", actor_person_id=actor.id, document_id=row.id)
    answer = await _answer(db, row.id)
    await db.commit()
    return answer


async def remove_share(
    db: AsyncSession,
    actor: Actor,
    public_id: UUID,
    person_id: UUID | None,
    team: TeamKey | None,
) -> None:
    """Take a share back."""
    row = await readable(db, actor, public_id, lock=True)
    if not can_manage(row, actor):
        raise forbidden()
    person_key, team_key = await _grantee(db, person_id, team)
    if not await shares.remove(db, row.id, person_id=person_key, team_id=team_key):
        raise not_found()
    await shares.recompute_readers(db, [row.id])
    await documents.change(db, row.id)
    await documents.change_attachments(db, row.id)
    await audit.record(db, "unshare", actor_person_id=actor.id, document_id=row.id)
    await db.commit()
