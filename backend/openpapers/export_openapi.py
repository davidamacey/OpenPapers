"""Write the OpenAPI contract to ``contracts/openapi.json``, and the schema of the feed OpenSuite
reads to ``suite-feed.schema.json`` beside it.

usage: python -m openpapers.export_openapi [--check] [PATH]

Provenance: copied from OpenSuite's backend/opensuite/export_openapi.py (commit b724b6f).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from .main import create_app
from .schemas.common import ErrorBody
from .schemas.suite import DeletedPage, FeedAsset, FeedPage, Whoami

DEFAULT = Path("contracts/openapi.json")
FEED_SCHEMA = "suite-feed.schema.json"
# The answers OpenSuite reads; each is under "$defs" by its name.
FEED_ANSWERS: tuple[type[BaseModel], ...] = (FeedPage, FeedAsset, DeletedPage, Whoami, ErrorBody)


def contract_text() -> str:
    """The contract as the file holds it."""
    return json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"


def feed_schema_text() -> str:
    """The feed's JSON Schema as the file holds it."""
    _, schema = models_json_schema(
        [(model, "serialization") for model in FEED_ANSWERS],
        title="The answers of OpenPapers to OpenSuite",
    )
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main() -> int:
    """Write the contracts, or with ``--check`` report that a file is out of date."""
    parser = argparse.ArgumentParser(description="Export the OpenAPI contract.")
    parser.add_argument("path", nargs="?", type=Path, default=DEFAULT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = {args.path: contract_text(), args.path.with_name(FEED_SCHEMA): feed_schema_text()}
    stale = []
    for path, text in files.items():
        if not args.check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        elif not path.is_file() or path.read_text(encoding="utf-8") != text:
            stale.append(path)
    for path in stale:
        sys.stderr.write(f"{path} is out of date: run python -m openpapers.export_openapi\n")
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
