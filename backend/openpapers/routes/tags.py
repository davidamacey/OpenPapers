"""Tags, the rules that set them, and the tags of a document."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, status

from ..schemas import tags as wire
from ..services import tags
from .deps import REFUSALS, Db, Me

router = APIRouter(prefix="/v1", tags=["tags"], responses=REFUSALS)


@router.get("/tags", operation_id="list_tags")
async def list_tags(actor: Me, db: Db) -> wire.TagList:
    """Every tag."""
    return await tags.list_tags(db)


@router.post("/tags", operation_id="add_tag")
async def add_tag(body: wire.TagIn, actor: Me, db: Db) -> wire.Tag:
    """Make a tag."""
    return await tags.add_tag(db, actor, body)


@router.patch("/tags/{tag_id}", operation_id="change_tag")
async def change_tag(tag_id: UUID, body: wire.TagChange, actor: Me, db: Db) -> wire.Tag:
    """Rename or recolour a tag (admins)."""
    return await tags.change_tag(db, actor, tag_id, body)


@router.delete("/tags/{tag_id}", operation_id="delete_tag", status_code=status.HTTP_204_NO_CONTENT)
async def delete_tag(tag_id: UUID, actor: Me, db: Db) -> None:
    """Remove a tag from everything (admins)."""
    await tags.delete_tag(db, actor, tag_id)


@router.get("/tag-rules", operation_id="list_tag_rules")
async def list_tag_rules(actor: Me, db: Db) -> wire.TagRuleList:
    """Every rule."""
    return await tags.list_rules(db, actor)


@router.post("/tag-rules", operation_id="add_tag_rule")
async def add_tag_rule(body: wire.TagRuleIn, actor: Me, db: Db) -> wire.TagRule:
    """Make a rule (admins)."""
    return await tags.add_rule(db, actor, body)


@router.patch("/tag-rules/{rule_id}", operation_id="change_tag_rule")
async def change_tag_rule(
    rule_id: UUID, body: wire.TagRuleChange, actor: Me, db: Db
) -> wire.TagRule:
    """Change a rule (admins)."""
    return await tags.change_rule(db, actor, rule_id, body)


@router.delete(
    "/tag-rules/{rule_id}",
    operation_id="delete_tag_rule",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_tag_rule(rule_id: UUID, actor: Me, db: Db) -> None:
    """Remove a rule (admins)."""
    await tags.delete_rule(db, actor, rule_id)


@router.get("/documents/{document_id}/tags", operation_id="list_document_tags")
async def list_document_tags(document_id: UUID, actor: Me, db: Db) -> wire.TagList:
    """A document's tags."""
    return await tags.document_tags(db, actor, document_id)


@router.put("/documents/{document_id}/tags", operation_id="set_document_tags")
async def set_document_tags(
    document_id: UUID, body: wire.DocumentTagsIn, actor: Me, db: Db
) -> wire.TagList:
    """Replace a document's tags."""
    return await tags.set_document_tags(db, actor, document_id, body)


@router.get("/library/years", operation_id="list_library_years")
async def list_library_years(actor: Me, db: Db) -> wire.YearList:
    """The years that hold documents the person may read."""
    return await tags.years(db, actor)
