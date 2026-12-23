#!/bin/bash
# Fail on HIGH and CRITICAL vulnerabilities in the built images (allowlist in scripts/release/).
# Provenance: copied from OpenSuite's scripts/scan_images.sh (commit 4752f1a).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

# Other projects scan on this host too: an in-memory scan cache does not wait for their lock.
export TRIVY_CACHE_BACKEND="${TRIVY_CACHE_BACKEND:-memory}"

status=0
for image in openpapers-api:dev openpapers-web:dev openpapers-postgres:dev openpapers-gotenberg:dev; do
    echo "== $image"
    scripts/release/trivy_gate.sh image "$image" || status=1
done
exit "$status"
