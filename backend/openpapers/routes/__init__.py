"""One module per area of the API, each a thin adapter over its service."""

from __future__ import annotations

from fastapi import APIRouter

from . import (
    ask,
    documents,
    files,
    links,
    page_text,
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

ROUTERS: tuple[APIRouter, ...] = (
    files.email_router,
    status.router,
    session.router,
    uploads.router,
    documents.router,
    files.router,
    pages.router,
    page_text.router,
    shares.router,
    search.router,
    ask.router,
    links.router,
    public.router,
    tags.router,
    sources.router,
    suite.router,
    service.router,
)
