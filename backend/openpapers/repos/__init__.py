"""Every SQL statement of the API, one module per area."""

from typing import Any

from sqlalchemy import Select

# A statement with any columns.
type Query = Select[*tuple[Any, ...]]
