"""One module per area of the API, each a thin adapter over its service."""

from __future__ import annotations

from fastapi import APIRouter

from . import (
    ask,
    documents,
    files,
    links,
    pages,
    public,
    search,
    service,
    session,
    shares,
    sources,
    status,
    suite,
    tags,
    uploads,
)

ROUTERS: tuple[APIRouter, ...] = tuple(
    module.router
    for module in (
        status,
        session,
        uploads,
        documents,
        files,
        pages,
        shares,
        search,
        ask,
        links,
        public,
        tags,
        sources,
        suite,
        service,
    )
)
