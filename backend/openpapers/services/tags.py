"""Tags on documents, the list of them and the rules that set them.

Tags are the household's: a child reads them and changes none. Renaming, removing and the rules
are an admin's. The ``sensitive`` tag keeps a document from Ask, so it is never renamed or removed,
and only who manages a document takes it off.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import regex
from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import PapersError, bad_request, forbidden, not_found
from ..repos import documents, tags
from ..repos.documents import SENSITIVE_TAG
from ..schemas import tags as wire
from .documents import can_edit, can_manage, readable
from .people import Actor

MAX_TAGS = 200
MAX_RULES = 200


def _tag(row: Row[Any]) -> wire.Tag:
    return wire.Tag(id=row.public_id, name=row.name, colour=row.colour)


def _rule(row: Row[Any]) -> wire.TagRule:
    return wire.TagRule(
        id=row.public_id,
        match=row.match,
        algorithm=row.algorithm,
        tag_id=row.tag_public_id,
        enabled=row.enabled,
    )


def _require_adult(actor: Actor) -> None:
    if actor.role == "child":
        raise forbidden()


def _require_admin(actor: Actor) -> None:
    if not actor.is_admin:
        raise forbidden()


def _clean_name(raw: str) -> str:
    name = " ".join(raw.split())
    if not name:
        raise bad_request("A tag needs a name.")
    # The reserved name is matched whatever its case; it is kept in one.
    return SENSITIVE_TAG if name.lower() == SENSITIVE_TAG else name


def _taken() -> PapersError:
    return PapersError(409, "duplicate", "There is a tag of that name.")


async def resolve(db: AsyncSession, public_ids: Sequence[UUID]) -> list[Row[Any]]:
    """The tags of these ids; 400 when one of them is none."""
    wanted = list(dict.fromkeys(public_ids))
    found = await tags.by_public_ids(db, wanted) if wanted else []
    if len(found) != len(wanted):
        raise bad_request("That tag does not exist.")
    return found


async def _one(db: AsyncSession, public_id: UUID) -> Row[Any]:
    found = await tags.by_public_ids(db, [public_id])
    if not found:
        raise not_found()
    return found[0]


async def list_tags(db: AsyncSession) -> wire.TagList:
    return wire.TagList(items=[_tag(row) for row in await tags.list_all(db, MAX_TAGS)])


async def add_tag(db: AsyncSession, actor: Actor, body: wire.TagIn) -> wire.Tag:
    _require_adult(actor)
    name = _clean_name(body.name)
    if await tags.by_name(db, name) is not None:
        raise _taken()
    if await tags.count(db) >= MAX_TAGS:
        raise bad_request("There are too many tags.")
    try:
        public_id = await tags.add(db, name, body.colour)
    except IntegrityError:
        raise _taken() from None
    answer = _tag(await _one(db, public_id))
    await db.commit()
    return answer


async def change_tag(
    db: AsyncSession, actor: Actor, public_id: UUID, body: wire.TagChange
) -> wire.Tag:
    _require_admin(actor)
    row = await _one(db, public_id)
    given = body.model_dump(exclude_unset=True)
    if "name" in given:
        if given["name"] is None:
            raise bad_request()
        given["name"] = _clean_name(given["name"])
        if given["name"] != row.name:
            if row.name.lower() == SENSITIVE_TAG:
                raise forbidden()
            other = await tags.by_name(db, given["name"])
            if other is not None and other.id != row.id:
                raise _taken()
    if given:
        await tags.change(db, row.id, **given)
        await tags.touch_tagged(db, row.id)
    answer = _tag(await _one(db, public_id))
    await db.commit()
    return answer


async def delete_tag(db: AsyncSession, actor: Actor, public_id: UUID) -> None:
    _require_admin(actor)
    row = await _one(db, public_id)
    if row.name.lower() == SENSITIVE_TAG:
        raise forbidden()
    await tags.touch_tagged(db, row.id)
    await tags.remove(db, row.id)
    await db.commit()


async def document_tags(db: AsyncSession, actor: Actor, document_id: UUID) -> wire.TagList:
    row = await readable(db, actor, document_id)
    return wire.TagList(items=[_tag(t) for t in await tags.of_document(db, row.id)])


async def set_document_tags(
    db: AsyncSession, actor: Actor, document_id: UUID, body: wire.DocumentTagsIn
) -> wire.TagList:
    """Replace a document's tags; ``sensitive`` reaches an e-mail's attachments too."""
    row = await readable(db, actor, document_id, lock=True)
    if not can_edit(row, actor):
        raise forbidden()
    wanted = {t.id: t for t in await resolve(db, body.tag_ids)}
    held = {t.id: t for t in await tags.of_document(db, row.id)}
    added = [wanted[key] for key in wanted.keys() - held.keys()]
    removed = [held[key] for key in held.keys() - wanted.keys()]
    hidden = [t for t in removed if t.name.lower() == SENSITIVE_TAG]
    if hidden and not can_manage(row, actor):
        raise forbidden()
    if added or removed:
        await tags.put(db, [row.id], [t.id for t in added])
        await tags.remove_from(db, [row.id], [t.id for t in removed])
        below = documents.attachments_below(row.id)
        await tags.put(db, below, [t.id for t in added if t.name.lower() == SENSITIVE_TAG])
        await tags.remove_from(db, below, [t.id for t in hidden])
        await documents.change(db, row.id)
        await documents.change_attachments(db, row.id)
    answer = wire.TagList(items=[_tag(t) for t in await tags.of_document(db, row.id)])
    await db.commit()
    return answer


async def years(db: AsyncSession, actor: Actor) -> wire.YearList:
    return wire.YearList(years=await tags.years(db, actor.id))


def _check_pattern(algorithm: str, match: str) -> None:
    if not match.strip():
        raise bad_request("A rule needs words.")
    if algorithm == "regex":
        try:
            regex.compile(match)
        except regex.error:
            raise bad_request("That pattern is not valid.") from None


async def list_rules(db: AsyncSession, actor: Actor) -> wire.TagRuleList:
    _require_adult(actor)
    return wire.TagRuleList(items=[_rule(row) for row in await tags.rules(db, MAX_RULES)])


async def add_rule(db: AsyncSession, actor: Actor, body: wire.TagRuleIn) -> wire.TagRule:
    _require_admin(actor)
    _check_pattern(body.algorithm, body.match)
    tag = (await resolve(db, [body.tag_id]))[0]
    if len(await tags.rules(db, MAX_RULES)) >= MAX_RULES:
        raise bad_request("There are too many rules.")
    public_id = await tags.add_rule(
        db, match=body.match, algorithm=body.algorithm, tag_id=tag.id, enabled=body.enabled
    )
    answer = await _one_rule(db, public_id)
    await db.commit()
    return _rule(answer)


async def _one_rule(db: AsyncSession, public_id: UUID) -> Row[Any]:
    row = await tags.rule(db, public_id)
    if row is None:
        raise not_found()
    return row


async def change_rule(
    db: AsyncSession, actor: Actor, public_id: UUID, body: wire.TagRuleChange
) -> wire.TagRule:
    _require_admin(actor)
    row = await _one_rule(db, public_id)
    given = body.model_dump(exclude_unset=True)
    if any(value is None for value in given.values()):
        raise bad_request()
    _check_pattern(given.get("algorithm", row.algorithm), given.get("match", row.match))
    if "tag_id" in given:
        given["tag_id"] = (await resolve(db, [given["tag_id"]]))[0].id
    if given:
        await tags.change_rule(db, row.id, **given)
    answer = await _one_rule(db, public_id)
    await db.commit()
    return _rule(answer)


async def delete_rule(db: AsyncSession, actor: Actor, public_id: UUID) -> None:
    _require_admin(actor)
    row = await _one_rule(db, public_id)
    await tags.remove_rule(db, row.id)
    await db.commit()
