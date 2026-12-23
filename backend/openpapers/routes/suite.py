"""The change feed the portal reads."""

from __future__ import annotations

from ._stub import stub_router

router = stub_router(
    "suite",
    (
        ("GET", "/suite/assets", "list_suite_assets"),
        ("GET", "/suite/assets/{asset_id}", "get_suite_asset"),
        ("GET", "/suite/assets/{asset_id}/thumbnail", "get_suite_thumbnail"),
        ("GET", "/suite/deleted", "list_suite_deleted"),
    ),
)
