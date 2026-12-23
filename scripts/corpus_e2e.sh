#!/bin/bash
# Upload the listed GovDocs1 files (tests/corpus/govdocs1.tsv) to a running stack and check that each
# ends ready or with a typed refusal. Server waves only. A missing corpus folder fails, never skips.
# Extra arguments go to pytest.
#
# Needs the running API (OPENPAPERS_CORPUS_API_URL, default http://127.0.0.1:5874) and a test
# person's session token in OPENPAPERS_CORPUS_TOKEN. The corpus folder is OPENPAPERS_CORPUS_DIR.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

corpus="${OPENPAPERS_CORPUS_DIR:-/mnt/nas/ai/datasets/documents/govdocs1}"
if [[ ! -d "$corpus/files" ]]; then
    echo "corpus_e2e: no corpus in $corpus" >&2
    exit 1
fi
if [[ -z "${OPENPAPERS_CORPUS_TOKEN:-}" ]]; then
    echo "corpus_e2e: set OPENPAPERS_CORPUS_TOKEN to a test person's session token" >&2
    exit 1
fi

OPENPAPERS_CORPUS_DIR="$corpus" .venv/bin/pytest tests/corpus -m corpus --timeout 14000 "$@"
