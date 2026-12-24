"""One module per area of the API, each a thin adapter over its service."""

from __future__ import annotations

from fastapi import APIRouter

from . import (
    ask,
    documents,
    duplicates,
    files,
    household,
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
    duplicates.router,
    sources.router,
    household.router,
    suite.router,
    service.router,
)
