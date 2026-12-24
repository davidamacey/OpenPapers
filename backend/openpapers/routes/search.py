"""Search over what the person may read."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from ..repos.search import SqlSearchRepo
from ..schemas.search import SearchOut, SearchParams
from ..services.search import SearchRepo, SearchService, Vectors
from .deps import REFUSALS, Db, Searcher, Store

router = APIRouter(prefix="/v1", tags=["search"], responses=REFUSALS)


def query_vectors(request: Request) -> Vectors | None:
    """The process's query embedder. None: search is by words only."""
    vectors: Vectors | None = request.app.state.vectors
    return vectors


def search_repo(db: Db, actor: Searcher) -> SearchRepo:
    """The queries on this request's session; a program sees only what may leave the house."""
    return SqlSearchRepo(db, outward=actor.delegated)


def search_service(
    repo: Annotated[SearchRepo, Depends(search_repo)],
    vectors: Annotated[Vectors | None, Depends(query_vectors)],
    resources: Store,
) -> SearchService:
    """The service of one request."""
    return SearchService(repo, vectors, resources.settings)


Search = Annotated[SearchService, Depends(search_service)]


@router.get("/search", operation_id="search")
async def search(
    actor: Searcher, params: Annotated[SearchParams, Query()], service: Search
) -> SearchOut:
    """Pages that match, best first."""
    return await service.search(actor.id, params)
