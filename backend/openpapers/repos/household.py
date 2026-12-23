"""``household_setting``: its one row, read and written by primary key (``pk_household_setting``).

The statements are synchronous: the worker calls them in its own transactions and the API through
``AsyncSession.run_sync``.
"""

from __future__ import annotations

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..db.models import HouseholdSetting

_ROW = 1


def purge_originals_statement() -> Select[bool]:
    """``pk_household_setting``."""
    return select(HouseholdSetting.purge_originals).where(HouseholdSetting.id == _ROW)


def purge_originals(session: Session) -> bool:
    """Whether the purge deletes originals; no row means it was never turned on."""
    return bool(session.execute(purge_originals_statement()).scalar())


def set_purge_originals(session: Session, wanted: bool, person_id: int) -> None:
    """Make or change the row."""
    values = {"purge_originals": wanted, "updated_by": person_id}
    session.execute(
        insert(HouseholdSetting)
        .values(id=_ROW, **values)
        .on_conflict_do_update(
            index_elements=[HouseholdSetting.id], set_=values | {"updated_at": func.now()}
        )
    )
