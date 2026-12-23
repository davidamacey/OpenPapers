"""Who a service token is."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from ..auth.service_tokens import Caller
from ..schemas.suite import Whoami
from ..services import suite
from .deps import REFUSALS, Db, program

router = APIRouter(prefix="/v1", tags=["service"], responses=REFUSALS)


@router.get("/service/whoami", operation_id="whoami")
async def whoami(caller: Annotated[Caller, Depends(program(None))], db: Db) -> Whoami:
    """The program, its scopes and whom it may act for."""
    return await suite.whoami(db, caller)
