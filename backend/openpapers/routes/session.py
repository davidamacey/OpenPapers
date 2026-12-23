"""Sign-in and the signed-in person."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Request, status

from ..auth import gate
from ..schemas import session as wire
from ..services import people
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


@router.post("/session/gate", operation_id="sign_in_from_gate")
async def sign_in_from_gate(
    request: Request, db: Db, resources: Store, headers: Annotated[wire.GateHeaders, Header()]
) -> wire.SessionOut:
    """Exchange what the gate says about a visitor for a session token."""
    gate.check(request.app.state.gate_secret, headers.x_gate_secret)
    who = gate.identity(
        headers.remote_user, headers.remote_email, headers.remote_name, headers.remote_groups
    )
    return await gate.sign_in(db, resources, who)


@router.delete("/session", operation_id="sign_out", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(_actor: Me, resources: Store, token: Token) -> None:
    """End the session."""
    if token is not None:
        await resources.sessions.end(token)


@router.get("/me", operation_id="me")
async def me(actor: Me) -> wire.Me:
    """The signed-in person."""
    return actor.me()
