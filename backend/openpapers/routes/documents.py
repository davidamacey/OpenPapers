"""The library and one document."""

from __future__ import annotations

from collections.abc import AsyncIterable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent

from ..repos.documents import ListFilter
from ..schemas import documents as wire
from ..services import activity, documents, trash, uploads
from ..services.context import Paging
from ..services.people import Actor
from .deps import REFUSALS, Db, Me, Paged, Reader, ReaderContext, Signed, Store
from .uploads import MULTIPART_BODY, upload_of

router = APIRouter(prefix="/v1", tags=["documents"], responses=REFUSALS)


@router.get("/documents", operation_id="list_documents")
async def list_documents(
    signed: ReaderContext, query: Annotated[wire.LibraryQuery, Query()]
) -> wire.DocumentList:
    """What the person may read, newest first."""
    wanted = ListFilter(
        query.scope, query.sort, query.tag, query.kind, query.date_from, query.date_to
    )
    return await documents.list_documents(signed, wanted, Paging(query.cursor, query.limit))


@router.get("/documents/{document_id}", operation_id="get_document")
async def get_document(document_id: UUID, actor: Reader, db: Db) -> wire.Document:
    """One document."""
    return await documents.get_document(db, actor, document_id)


@router.patch("/documents/{document_id}", operation_id="change_document")
async def change_document(
    document_id: UUID, body: wire.DocumentChange, actor: Me, db: Db
) -> wire.Document:
    """Change the title, date, visibility or sensitive mark."""
    return await documents.change_document(db, actor, document_id, body)


@router.delete(
    "/documents/{document_id}",
    operation_id="delete_document",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(document_id: UUID, actor: Me, db: Db) -> None:
    """Move a document to the trash."""
    await trash.delete_document(db, actor, document_id)


@router.post("/documents/{document_id}/restore", operation_id="restore_document")
async def restore_document(document_id: UUID, actor: Me, db: Db) -> wire.Document:
    """Take a document out of the trash."""
    return await trash.restore_document(db, actor, document_id)


@router.post(
    "/documents/{document_id}/reprocess",
    operation_id="reprocess_document",
    status_code=status.HTTP_202_ACCEPTED,
)
async def reprocess_document(document_id: UUID, signed: Signed) -> wire.Document:
    """Run the processing again."""
    return await documents.reprocess_document(signed, document_id)


@router.get("/documents/{document_id}/versions", operation_id="list_versions")
async def list_versions(document_id: UUID, signed: Signed, page: Paged) -> wire.VersionList:
    """The contents the document has held."""
    return await documents.list_versions(signed, document_id, page)


@router.post(
    "/documents/{document_id}/versions",
    operation_id="add_version",
    status_code=status.HTTP_202_ACCEPTED,
    openapi_extra=MULTIPART_BODY,
)
async def add_version(document_id: UUID, request: Request, signed: Signed) -> wire.UploadResult:
    """A new content for the document."""
    return await uploads.upload_version(signed, document_id, upload_of(request))


@router.get("/documents/{document_id}/activity", operation_id="list_activity")
async def list_activity(document_id: UUID, signed: Signed, page: Paged) -> wire.ActivityList:
    """Who did what to the document; for who manages it."""
    return await activity.list_activity(signed, document_id, page)


async def _watched(document_id: UUID, actor: Me, resources: Store) -> Actor:
    # Before the stream starts, so that a document outside access is a 404 and not an empty stream.
    async with resources.sessions_db() as db:
        await documents.readable(db, actor, document_id)
    return actor


@router.get(
    "/documents/{document_id}/events",
    operation_id="document_events",
    response_class=EventSourceResponse,
    responses={200: {"model": wire.DocumentEvent}},
)
async def document_events(
    document_id: UUID, actor: Annotated[Actor, Depends(_watched)], resources: Store
) -> AsyncIterable[ServerSentEvent]:
    """The processing stages as they change, as server-sent ``state`` events."""
    async for event in documents.events(resources, actor, document_id):
        yield ServerSentEvent(event="state", data=event)
