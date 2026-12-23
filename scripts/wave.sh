#!/bin/bash
# The test wave on a merged tree (docs/design/00_plan.md sections 22 and 23). Every step is bounded;
# run one step per background job, or `all`.
# Provenance: copied from OpenSuite's scripts/wave.sh (commit 4752f1a).
#
#   scripts/wave.sh hooks    every hook on all files, commit and push stages
#   scripts/wave.sh unit     unit, contract and web tests
#   scripts/wave.sh engine   the Rust engine's tests (fetches the pinned PDFium first)
#   scripts/wave.sh db       database tests and query plans
#   scripts/wave.sh bench    search and engine benchmarks at full size (server only)
#   scripts/wave.sh images   build the images and pass them through the Trivy gate
#   scripts/wave.sh e2e      browser tests with fake services and a fake model
#   scripts/wave.sh corpus   the GovDocs1 sample through a running stack (server only)
#   scripts/wave.sh all      every step but `corpus`; a failed step does not stop the others. When the
#                            images step built them, e2e reuses those images (scripts/e2e.sh)
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$root/.claude/tmp/target}"

# `cargo-test` is left to the engine step, which runs the same tests.
step_hooks() {
    timeout 1800 .venv/bin/pre-commit run --all-files --show-diff-on-failure
    SKIP=cargo-test timeout 1800 .venv/bin/pre-commit run --all-files --hook-stage pre-push \
        --show-diff-on-failure
}

step_unit() {
    timeout 900 .venv/bin/pytest tests/unit tests/contract -v
    (cd frontend && timeout 600 npm test)
}

# The engine loads PDFium at run time from the library path. In a subshell: the path ends with it.
step_engine() (
    timeout 700 scripts/fetch_pdfium.sh "$root/.claude/tmp/pdfium"
    export LD_LIBRARY_PATH="$root/.claude/tmp/pdfium/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    cd engine && timeout 1800 cargo test --workspace --locked
)

# In a subshell: its variables and its trap end with it.
step_db() (
    trap 'scripts/db_stack.sh down' EXIT
    scripts/db_stack.sh up > /dev/null
    eval "$(scripts/db_stack.sh env)"
    # The search plan tests seed two million chunks (about 30 minutes on their own).
    timeout 3600 .venv/bin/pytest tests/db -v -m db
)

# The sizes of the plan (docs/design/00_plan.md section 23); the memory cap keeps the seeding of two
# million chunks from taking the host.
step_bench() (
    trap 'scripts/db_stack.sh down' EXIT
    scripts/db_stack.sh up > /dev/null
    eval "$(scripts/db_stack.sh env)"
    # The stack's database starts empty: migrate it, then seed it with words of the GovDocs1 sample.
    # Settings asks for a store folder; migrating never writes to it.
    OPENPAPERS_STORE_DIR="$root/.claude/tmp" timeout 300 .venv/bin/alembic -c backend/alembic.ini upgrade head
    timeout 7200 systemd-run --user --scope --quiet -p MemoryMax=16G \
        nice -n 19 env PYTHONPATH="$root/backend" .venv/bin/python scripts/bench_search.py --seed --chunks 2000000 \
        --corpus "${OPENPAPERS_CORPUS_DIR:-/mnt/nas/ai/datasets/documents/govdocs1}"
    timeout 700 scripts/fetch_pdfium.sh "$root/.claude/tmp/pdfium"
    timeout 3600 scripts/bench_engine.sh
)

# Returns 3 when the build failed, 1 when an image did not pass the gate.
step_images() {
    local image status=0
    timeout 3600 docker compose build || return 3
    # Other projects scan on this host too: an in-memory scan cache does not wait for their lock.
    export TRIVY_CACHE_BACKEND="${TRIVY_CACHE_BACKEND:-memory}"
    for image in openpapers-api:dev openpapers-web:dev openpapers-postgres:dev openpapers-gotenberg:dev; do
        echo "== $image"
        timeout 900 scripts/release/trivy_gate.sh image "$image" || status=1
    done
    return "$status"
}

step_e2e() {
    timeout 3600 scripts/e2e.sh
}

step_corpus() {
    timeout 14400 scripts/corpus_e2e.sh
}

case "${1:-}" in
    hooks | unit | engine | db | bench | images | e2e | corpus)
        "step_$1"
        ;;
    all)
        failed=()
        unset OPENPAPERS_E2E_PREBUILT
        for name in hooks unit engine db bench images e2e; do
            echo "=== wave: $name"
            # A child process, so that `set -e` still stops a step at its first failure.
            status=0
            "$root/scripts/wave.sh" "$name" || status=$?
            [[ "$status" -eq 0 ]] || failed+=("$name")
            # Built, even if the gate then failed: e2e tests the images the gate saw. After a failed
            # build the flag stays unset, so that e2e never runs on images of an earlier run.
            if [[ "$name" == images && "$status" -le 1 ]]; then
                export OPENPAPERS_E2E_PREBUILT=1
            fi
        done
        if [[ ${#failed[@]} -gt 0 ]]; then
            echo "wave: failed: ${failed[*]}" >&2
            exit 1
        fi
        echo "wave: every step passed"
        ;;
    *)
        echo "usage: scripts/wave.sh hooks|unit|engine|db|bench|images|e2e|corpus|all" >&2
        exit 2
        ;;
esac
