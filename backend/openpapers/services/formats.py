"""Media types the app treats in a way of their own."""

from __future__ import annotations

# Read by the engine's ``sheet`` command into a grid, beside their view PDF (plan section 6).
SPREADSHEET_MIMES = frozenset(
    {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
        "application/vnd.oasis.opendocument.spreadsheet",
    }
)
