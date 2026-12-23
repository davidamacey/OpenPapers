#!/bin/bash
# Browser tests on a throw-away stack; extra arguments go to pytest. docker-compose.yaml +
# docker-compose.e2e.yaml with their own project, data, store and secrets; web on 127.0.0.1:5877.
# The owner's stack, .env, secrets, store and data are not touched.
# Provenance: copied from OpenSuite's scripts/e2e.sh (commit 4752f1a).
#
# OPENPAPERS_E2E_PREBUILT=1 (set by `scripts/wave.sh all` after its images step) uses the images
# already built from this tree. Unset, they are built.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# Only what is set below reaches the test stack.
for name in $(compgen -e | grep '^OPENPAPERS_' || true); do
    case "$name" in
        OPENPAPERS_MODELS_DIR | OPENPAPERS_E2E_*) ;;
        *) unset "$name" ;;
    esac
done
unset ORIGIN

work="$root/.claude/tmp/e2e"
network=openpapers-e2e-hearth
export OPENPAPERS_SECRETS_DIR="$work/secrets"
export OPENPAPERS_STORE_DIR="$work/store"
export OPENPAPERS_HEARTH_NETWORK="$network"
OPENPAPERS_UID="$(id -u)"
OPENPAPERS_GID="$(id -g)"
export OPENPAPERS_UID OPENPAPERS_GID

stack=(docker compose --env-file /dev/null -f docker-compose.yaml -f docker-compose.e2e.yaml)

cleanup() {
    status=$?
    if [[ "$status" -ne 0 ]]; then
        "${stack[@]}" ps -a || true
        "${stack[@]}" logs --tail 40 migrate api web || true
    fi
    "${stack[@]}" down -v --remove-orphans > /dev/null 2>&1 || true
    docker network rm "$network" > /dev/null 2>&1 || true
    rm -rf "$work"
    exit "$status"
}
trap cleanup EXIT

rm -rf "$work"
mkdir -p "$OPENPAPERS_STORE_DIR/staging"

# Secrets that live as long as this run.
scripts/make_secrets.sh > /dev/null

docker network inspect "$network" > /dev/null 2>&1 || docker network create "$network" > /dev/null

if [[ "${OPENPAPERS_E2E_PREBUILT:-}" != 1 ]]; then
    timeout 1800 "${stack[@]}" build api web postgres
fi
timeout 900 "${stack[@]}" up -d --wait --wait-timeout 600

export OPENPAPERS_E2E_URL=http://127.0.0.1:5877
.venv/bin/pytest tests/e2e -m e2e "$@"
