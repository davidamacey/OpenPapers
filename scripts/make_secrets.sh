#!/bin/bash
# Create the random secrets, one file each, mode 600, in ./secrets (OPENPAPERS_SECRETS_DIR changes
# it). A file that exists is kept and no value is ever printed.
# Provenance: copied from OpenSuite's scripts/make_secrets.sh (commit 4752f1a).
#
# Not made here: the keys other services issue, which only their owners can create. This script
# only reports whether those files are there. It never makes an empty one: an empty secret file
# stops the service.
#
#   anthropic_api_key   the Anthropic API key that Ask answers with
#   op_inference_key    OpenProcessor key with the `inference` scope only, for OCR
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
secrets="${OPENPAPERS_SECRETS_DIR:-$root/secrets}"

if [[ "$(id -u)" -eq 0 ]]; then
    echo "make_secrets: run as your own user, not root: the containers read these files as you" >&2
    exit 1
fi

umask 077
mkdir -p "$secrets"
chmod 700 "$secrets"

random_hex() {
    head -c 32 /dev/urandom | od -An -v -tx1 | tr -d ' \n'
}

# Write through a temporary file so that an interrupted run leaves no empty secret behind.
write_secret() {
    local path="$1" value="$2"
    printf '%s\n' "$value" > "$path.new"
    chmod 600 "$path.new"
    mv "$path.new" "$path"
    echo "created ${path#"$root"/}"
}

for name in db_password session_secret cursor_secret link_secret gotenberg_password gate_secret; do
    if [[ -s "$secrets/$name" ]]; then
        echo "kept    ${secrets#"$root"/}/$name"
    else
        write_secret "$secrets/$name" "$(random_hex)"
    fi
done

for name in anthropic_api_key op_inference_key; do
    if [[ -f "$secrets/$name" ]]; then
        chmod 600 "$secrets/$name"
        echo "found   ${secrets#"$root"/}/$name (yours)"
    else
        echo "absent  ${secrets#"$root"/}/$name (yours to add, if you need it)"
    fi
done

if [[ "$(id -u)" -ne 1000 || "$(id -g)" -ne 1000 ]]; then
    echo "note: add these lines to .env so the containers can read the secrets:"
    echo "OPENPAPERS_UID=$(id -u)"
    echo "OPENPAPERS_GID=$(id -g)"
fi
