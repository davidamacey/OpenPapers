"""The revisions on a real PostgreSQL with VectorChord (the db tier).

Provenance: copied from OpenSuite's tests/db/test_migrations.py (commit b724b6f), which follows the
claude-setup migration template.
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from pg_database import ALEMBIC_INI, alembic_config, scratch_database
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from openpapers.db.models import Base

pytestmark = pytest.mark.db

ALLOWED_IMPORT_ROOTS = {"alembic", "sqlalchemy", *sys.stdlib_module_names}
NAMED_OPS = {
    "create_check_constraint",
    "create_unique_constraint",
    "create_foreign_key",
    "create_primary_key",
    "create_index",
}
NAMED_SA = {
    "CheckConstraint",
    "UniqueConstraint",
    "ForeignKeyConstraint",
    "PrimaryKeyConstraint",
    "Index",
}


def scripts() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))


def revision_files() -> list[Path]:
    return sorted(Path(scripts().versions).glob("[0-9]*.py"))


@pytest.fixture
def database() -> Iterator[str]:
    with scratch_database() as url:
        yield url


@pytest.fixture
def config(database: str) -> Config:
    return alembic_config(database)


def test_an_empty_database_upgrades_to_head_with_the_seeds(config: Config, database: str) -> None:
    command.upgrade(config, "head")

    engine = create_engine(database, poolclass=NullPool)
    with engine.connect() as connection:
        teams = connection.execute(text("SELECT key FROM team ORDER BY id")).scalars().all()
        sources = connection.execute(text("SELECT kind, name FROM source")).all()
    assert teams == ["family", "kids"]
    assert [tuple(row) for row in sources] == [("upload", "Uploads")]


def test_downgrade_to_base_then_upgrade_again(config: Config, database: str) -> None:
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    engine = create_engine(database, poolclass=NullPool)
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == scripts().get_current_head()


def test_the_vector_index_keeps_its_search_width(config: Config, database: str) -> None:
    command.upgrade(config, "head")

    engine = create_engine(database, poolclass=NullPool)
    with engine.connect() as connection:
        options = connection.execute(
            text("SELECT reloptions FROM pg_class WHERE relname = 'ix_chunk_embedding_embedding'")
        ).scalar_one()
    assert options == ["epsilon=1.4"]


def test_there_is_exactly_one_head() -> None:
    heads = scripts().get_heads()

    assert len(heads) == 1, f"merge or rebase the revisions: heads are {heads}"


def test_the_models_match_the_migrations(config: Config, database: str) -> None:
    command.upgrade(config, "head")

    engine = create_engine(database, poolclass=NullPool)
    with engine.connect() as connection:
        drift = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert drift == []


def test_revisions_import_no_application_code() -> None:
    offenders = []
    for path in revision_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            roots = []
            if isinstance(node, ast.Import):
                roots = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                roots = [(node.module or ".").split(".")[0] if node.level == 0 else "."]
            offenders += [
                f"{path.name}: imports {r}" for r in roots if r not in ALLOWED_IMPORT_ROOTS
            ]

    assert revision_files()
    assert not offenders, offenders


def test_explicit_names_use_op_f() -> None:
    offenders = []
    for path in revision_files():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
            names = node.args[:1] if attr in NAMED_OPS else []
            if attr in NAMED_SA:
                names = [kw.value for kw in node.keywords if kw.arg == "name"]
            offenders += [
                f"{path.name}:{node.lineno}: {attr} has a bare name; wrap it in op.f()"
                for value in names
                if isinstance(value, (ast.Constant, ast.JoinedStr))
            ]

    assert not offenders, offenders
