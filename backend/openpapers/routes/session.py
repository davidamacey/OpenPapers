"""Sign-in and the signed-in person."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request, status

from ..schemas import session as wire
from ..services import people
from ._stub import stub_router
from .deps import REFUSALS, Db, Me, Store, Token

router = APIRouter(prefix="/v1", tags=["session"], responses=REFUSALS)


@router.post("/session", operation_id="sign_in")
async def sign_in(
    body: wire.SessionIn,
    request: Request,
    db: Db,
    resources: Store,
    x_forwarded_for: Annotated[str | None, Header()] = None,
) -> wire.SessionOut:
    """Exchange a name and password for a session token."""
    # The web overwrites this header with the visitor's address; it is not appended to.
    client = (x_forwarded_for or "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown"
    )
    return await people.sign_in(db, resources, body, client)


@router.delete("/session", operation_id="sign_out", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(_actor: Me, resources: Store, token: Token) -> None:
    """End the session."""
    if token is not None:
        await resources.sessions.end(token)


@router.get("/me", operation_id="me")
async def me(actor: Me) -> wire.Me:
    """The signed-in person."""
    return actor.me()


# The gate's sign-in arrives with the gate (phase 3).
gate_router = stub_router("session", (("POST", "/session/gate", "sign_in_from_gate"),))
