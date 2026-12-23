#!/bin/bash
# The engine's JSON Schema (contracts/engine/) and the Python models generated from it
# (backend/openpapers/clients/engine_models.py).
#
# usage: scripts/engine_schema.sh           write both from the engine's source
#        scripts/engine_schema.sh --check   fail when either differs from what the engine writes
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
schema="contracts/engine/engine.schema.json"
models="backend/openpapers/clients/engine_models.py"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$root/.claude/tmp/target}"
# The generator and the ruff it formats with are the project's own (requirements-dev.txt).
if [[ -d $root/.venv/bin ]]; then
    export PATH="$root/.venv/bin:$PATH"
fi

case "${1:-}" in
    "" | --check) ;;
    *)
        echo "usage: scripts/engine_schema.sh [--check]" >&2
        exit 2
        ;;
esac

out="$(mktemp -d)"
trap 'rm -rf "$out"' EXIT

(cd "$root/engine" && cargo run --locked --quiet -p papers_cli -- schema --out "$out" > /dev/null)
(cd "$root" && datamodel-codegen \
    --input "$out/engine.schema.json" --input-file-type jsonschema \
    --output "$out/engine_models.py" --output-model-type pydantic_v2.BaseModel \
    --target-python-version 3.12 --use-annotated --use-union-operator --use-standard-collections \
    --use-schema-description --use-field-description --disable-timestamp \
    --custom-file-header "# Generated from $schema by datamodel-codegen. Do not edit." \
    --formatters ruff-format ruff-check 2> "$out/codegen.log") || {
        cat "$out/codegen.log" >&2
        exit 1
    }

if [[ ${1:-} == --check ]]; then
    status=0
    diff -u "$root/$schema" "$out/engine.schema.json" || status=1
    diff -u "$root/$models" "$out/engine_models.py" || status=1
    if ((status)); then
        echo "engine_schema: out of date; run scripts/engine_schema.sh and commit both files" >&2
    fi
    exit "$status"
fi
cp "$out/engine.schema.json" "$root/$schema"
cp "$out/engine_models.py" "$root/$models"
echo "ok  $schema and $models"
