#!/bin/bash
# Vulnerability gate: fail on HIGH and CRITICAL findings that have a published fix, except those
# in a reasoned allowlist.
#
# usage: trivy_gate.sh [--allowlist FILE] [--severity LIST] [--include-unfixed] [image|fs|config] TARGET
#   image  scan a built image (default)         fs  scan a directory (lockfiles)
#   config scan Dockerfiles and compose files
#
# Findings with no fixed version are left out (the owner's ruling of 2026-12-23, as OpenTranscribe
# does: a base-image package with no fix cannot be acted on, and fails the gate the day its fix
# ships). --include-unfixed scans them too.
# https://trivy.dev/latest/docs/configuration/filtering/
#
# Allowlist (default scripts/release/trivy-allowlist.txt): one entry per line,
# `CVE-2025-0001 exp:YYYY-MM-DD # reason`. A line with no reason, no date or a past date is
# rejected (exit 2). Blank lines and lines that start with # are comments.
# Exit: 0 clean, 1 findings, 2 unusable input (a gate that cannot run must not look green).
set -euo pipefail

allowlist="scripts/release/trivy-allowlist.txt"
severity="${SCAN_SEVERITY:-HIGH,CRITICAL}"
extra=(--ignore-unfixed)
while [[ $# -gt 0 ]]; do
    case "$1" in
        --allowlist)
            allowlist="$2"; shift 2
            ;;
        --severity)
            severity="$2"; shift 2
            ;;
        --include-unfixed)
            extra=(); shift
            ;;
        *) break ;;
    esac
done
mode="image"
if [[ "${1:-}" =~ ^(image|fs|config)$ ]]; then
    mode="$1"
    shift
fi
target="${1:-}"
[[ -n "$target" ]] || {
    echo "usage: trivy_gate.sh [options] [image|fs|config] TARGET" >&2; exit 2
}
command -v trivy > /dev/null || {
    echo "trivy_gate: trivy is not installed" >&2; exit 2
}

ignorefile="$(mktemp)"
trap 'rm -f "$ignorefile"' EXIT
if [[ -f "$allowlist" ]]; then
    lineno=0
    while IFS= read -r line || [[ -n "$line" ]]; do
        lineno=$((lineno + 1))
        [[ -z "${line//[[:space:]]/}" || "$line" =~ ^[[:space:]]*# ]] && continue
        if [[ ! "$line" =~ ^[[:space:]]*([A-Za-z0-9_.:/-]+)[[:space:]]+exp:([0-9]{4}-[0-9]{2}-[0-9]{2})[[:space:]]+#[[:space:]]*([^[:space:]].*)$ ]]; then
            echo "trivy_gate: $allowlist:$lineno: expected 'ID exp:YYYY-MM-DD # reason': $line" >&2
            exit 2
        fi
        id="${BASH_REMATCH[1]}" expires="${BASH_REMATCH[2]}"
        if [[ "$expires" < "$(date -u +%F)" ]]; then
            echo "trivy_gate: $allowlist:$lineno: $id expired on $expires: review it" >&2
            exit 2
        fi
        # Trivy's own ignore-file syntax carries the date as well.
        echo "$id exp:$expires" >> "$ignorefile"
    done < "$allowlist"
fi

args=(--severity "$severity" --exit-code 1 --ignorefile "$ignorefile")
# `trivy config` rejects --no-progress, --scanners and --ignore-unfixed (0.76) and would print its
# usage instead of scanning; a misconfiguration has no "fixed version" anyway.
if [[ "$mode" == "config" ]]; then
    extra=()
else
    args+=(--no-progress --scanners vuln)
fi
exec trivy "$mode" "${args[@]}" "${extra[@]}" "$target"
