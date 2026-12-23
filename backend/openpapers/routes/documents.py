"""The library and one document."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "documents",
    (
        ("GET", "/documents", "list_documents"),
        ("GET", "/documents/{document_id}", "get_document"),
        ("PATCH", "/documents/{document_id}", "change_document"),
        ("DELETE", "/documents/{document_id}", "delete_document"),
        ("POST", "/documents/{document_id}/restore", "restore_document"),
        ("POST", "/documents/{document_id}/reprocess", "reprocess_document"),
        ("GET", "/documents/{document_id}/versions", "list_versions"),
        ("POST", "/documents/{document_id}/versions", "add_version"),
        ("GET", "/documents/{document_id}/events", "document_events"),
    ),
)
