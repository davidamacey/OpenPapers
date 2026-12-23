"""The guest view behind a share link: no sign-in, one link's session in a cookie."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import FileResponse

from ..schemas import links as wire
from ..services import files, links
from .deps import REFUSALS, Client, Db, Paged, Store

router = APIRouter(prefix="/v1/public/links/{token}", tags=["public"], responses=REFUSALS)

Token = Annotated[str, PathParam(max_length=200)]
# The web sets this cookie, HttpOnly and scoped to the link's own pages.
Session = Annotated[str | None, Cookie(alias="openpapers_link", max_length=200)]


@router.post("/open", operation_id="open_link")
async def open_link(
    token: Token, body: wire.LinkOpenIn, client: Client, db: Db, resources: Store
) -> wire.LinkSession:
    """Open a link, with its passphrase when it has one. Limited per client."""
    passphrase = None if body.passphrase is None else body.passphrase.get_secret_value()
    return await links.open_link(db, resources, token, passphrase, client)


def guest_of(token: Token, db: Db, resources: Store, session: Session = None) -> links.Guest:
    """The link's token and the guest's session."""
    return links.Guest(db, resources, token, session)


Guest = Annotated[links.Guest, Depends(guest_of)]


@router.get("/document", operation_id="get_linked_document")
async def get_linked_document(guest: Guest, page: Paged) -> wire.GuestDocument:
    """The document behind an opened link."""
    return await links.guest_document(guest, page)


@router.get(
    "/file",
    operation_id="get_linked_file",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
async def get_linked_file(
    guest: Guest, request: Request, variant: files.Variant = "original"
) -> FileResponse:
    """The file, when the link allows a download; with Range."""
    from_start = request.headers.get("range", "bytes=0-").startswith("bytes=0-")
    found = await links.guest_file(guest, variant, from_start=from_start)
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))


@router.get(
    "/pages/{page_no}/image",
    operation_id="get_linked_page_image",
    response_class=FileResponse,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def get_linked_page_image(
    guest: Guest,
    page_no: Annotated[int, PathParam(ge=1, le=1_000_000)],
    size: files.ImageSize = "page",
    if_none_match: Annotated[str, Header()] = "",
) -> Response:
    """One page as a JPEG."""
    found = await links.guest_page_image(guest, page_no, size)
    if found.headers["ETag"] in (tag.strip() for tag in if_none_match.split(",")):
        return Response(status_code=304, headers=dict(found.headers))
    return FileResponse(found.path, media_type=found.media_type, headers=dict(found.headers))
