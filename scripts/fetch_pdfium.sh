#!/bin/bash
# Fetch the pinned PDFium build (bblanchon/pdfium-binaries, release chromium/8179), verify its
# sha256 and unpack it: the library in <folder>/lib/, its licences beside it (ATTRIBUTION.md).
#
# usage: scripts/fetch_pdfium.sh [folder]     default: .claude/tmp/pdfium
#
# The pin matches the `pdfium_8179` feature of pdfium-render in engine/.
set -euo pipefail

RELEASE="chromium%2F8179"
declare -A SHA256=(
    [x64]="b4766a6bf2856efbcc6c3cc7d6ae9022bdc6bb36ddc1acdd92d1f1873f773f4b"
    [arm64]="18bb6d568257b28d14f6c3b8bfb48caf73d4615b319ca4d43b424c2a03431d9f"
)

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
dest="${1:-$root/.claude/tmp/pdfium}"

case "$(uname -m)" in
    x86_64) arch=x64 ;;
    aarch64 | arm64) arch=arm64 ;;
    *)
        echo "fetch_pdfium: no pinned build for $(uname -m)" >&2
        exit 1
        ;;
esac
for tool in curl sha256sum tar; do
    command -v "$tool" > /dev/null || {
        echo "fetch_pdfium: $tool is missing" >&2
        exit 1
    }
done

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
archive="$work/pdfium.tgz"
curl --fail --silent --show-error --location --retry 3 --connect-timeout 10 --max-time 600 \
    -o "$archive" \
    "https://github.com/bblanchon/pdfium-binaries/releases/download/$RELEASE/pdfium-linux-$arch.tgz"
echo "${SHA256[$arch]}  $archive" | sha256sum --check --quiet -

mkdir -p "$dest"
tar --extract --gzip --no-same-owner --file "$archive" --directory "$dest"
[[ -f "$dest/lib/libpdfium.so" ]] || {
    echo "fetch_pdfium: no lib/libpdfium.so in the archive" >&2
    exit 1
}
echo "ok  $dest/lib/libpdfium.so"
