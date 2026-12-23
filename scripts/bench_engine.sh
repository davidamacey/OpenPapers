#!/bin/bash
# Measure papers-engine against the targets of docs/design/00_plan.md section 11.4 and fail when one
# is missed.
#
# usage: scripts/bench_engine.sh [folder of PDFs]     (e.g. the GovDocs1 sample; optional)
#
# Builds the release binary unless PAPERS_ENGINE names one. PDFium comes from PAPERS_PDFIUM_DIR or
# from scripts/fetch_pdfium.sh. The scratch files go to .claude/tmp/ and are removed on exit.
# BENCH_PAGES (500), BENCH_SCAN_FILES (300000) and BENCH_STORE_MB (500) shrink a trial run.
#
# "images, pages/s" is all of analyze: geometry, the 1200 px page images and the 320 px thumbnails.
# "Geometry alone >= 60 pages/s" is not measured here: analyze has no geometry-only mode.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
python="${PYTHON:-$root/.venv/bin/python}"
corpus="${1:-}"
pages="${BENCH_PAGES:-500}"
scan_files="${BENCH_SCAN_FILES:-300000}"
store_mb="${BENCH_STORE_MB:-500}"
export PAPERS_PDFIUM_DIR="${PAPERS_PDFIUM_DIR:-$root/.claude/tmp/pdfium/lib}"

die() {
    echo "bench_engine: $*" >&2
    exit 1
}

[[ -x $python ]] || die "no Python with reportlab at $python (set PYTHON)"
[[ -x /usr/bin/time ]] || die "GNU time is missing"
[[ -d $PAPERS_PDFIUM_DIR ]] || die "no PDFium; run scripts/fetch_pdfium.sh"

engine="${PAPERS_ENGINE:-}"
if [[ -z $engine ]]; then
    (cd "$root/engine" && cargo build --release --locked -p papers_cli)
    engine="${CARGO_TARGET_DIR:-$root/engine/target}/release/papers-engine"
fi
[[ -x $engine ]] || die "no engine at $engine"

mkdir -p "$root/.claude/tmp"
work="$(mktemp -d "$root/.claude/tmp/bench-engine.XXXXXX")"
# Blobs are read-only files in writable folders, so a plain recursive remove works.
trap 'rm -rf "$work"' EXIT
mkdir "$work/store" "$work/library"

failed=0

# check <name> <measured> <at-least|at-most> <target>
check() {
    local verdict=ok
    if ! awk -v got="$2" -v how="$3" -v want="$4" \
        'BEGIN { exit !(how == "at-least" ? got >= want : got <= want) }'; then
        verdict=MISSED
        failed=1
    fi
    printf '%-34s %10s   %s %s   %s\n' "$1" "$2" "$3" "$4" "$verdict"
}

# since <start of EPOCHREALTIME>
since() {
    awk -v start="$1" -v end="$EPOCHREALTIME" 'BEGIN { printf "%.3f", end - start }'
}

# ratio <numerator> <denominator>
ratio() {
    awk -v a="$1" -v b="$2" 'BEGIN { printf "%.1f", (b > 0 ? a / b : 0) }'
}

# field <name of a top-level string field>, JSON on stdin
field() {
    "$python" -I -c 'import json, sys; print(json.load(sys.stdin)[sys.argv[1]])' "$1"
}

# page_count, the answer of analyze on stdin
page_count() {
    "$python" -I -c 'import json, sys; print(len(json.load(sys.stdin)["pages"]))'
}

put() {
    "$engine" store --store "$work/store" --input "$1" | field sha256
}

# --- analyze: speed and memory ------------------------------------------------------------------
"$python" -I - "$work/long.pdf" "$pages" << 'EOF'
import sys

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

canvas = Canvas(sys.argv[1], pagesize=A4)
for page in range(int(sys.argv[2])):
    for line in range(45):
        text = f"Page {page + 1}, line {line + 1}: the quick brown fox jumps over the lazy dog."
        canvas.drawString(56, 790 - 16 * line, text)
    canvas.showPage()
canvas.save()
EOF
sha="$(put "$work/long.pdf")"
start=$EPOCHREALTIME
/usr/bin/time -o "$work/rss" -f '%M' \
    "$engine" analyze --store "$work/store" --sha256 "$sha" --recipe 1 > "$work/analyze.json"
seconds="$(since "$start")"
check "images, pages/s" "$(ratio "$(page_count < "$work/analyze.json")" "$seconds")" at-least 15
check "analyze $pages pages, peak RSS MiB" "$(ratio "$(tail -n 1 "$work/rss")" 1024)" at-most 600

if [[ -n $corpus ]]; then
    total=0
    refused=0
    spent=0
    shopt -s nullglob
    for file in "$corpus"/*.pdf; do
        # Refused files are counted, not timed.
        if ! sha="$(put "$file")"; then
            refused=$((refused + 1))
            continue
        fi
        start=$EPOCHREALTIME
        if "$engine" analyze --store "$work/store" --sha256 "$sha" --recipe 1 \
            > "$work/analyze.json"; then
            spent="$(awk -v a="$spent" -v b="$(since "$start")" 'BEGIN { print a + b }')"
            total=$((total + $(page_count < "$work/analyze.json")))
        else
            refused=$((refused + 1))
        fi
    done
    echo "corpus: $total pages, $refused files refused or failed"
    check "images on the corpus, pages/s" "$(ratio "$total" "$spent")" at-least 15
fi

# --- store: throughput --------------------------------------------------------------------------
head -c "$((store_mb * 1024 * 1024))" /dev/urandom > "$work/big.bin"
start=$EPOCHREALTIME
put "$work/big.bin" > /dev/null
seconds="$(since "$start")"
check "store, MB/s" "$(ratio "$((store_mb * 1048576 / 1000000))" "$seconds")" at-least 400

# --- scan: unchanged files with a warm manifest -------------------------------------------------
"$python" -I - "$work/library" "$scan_files" << 'EOF'
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
for number in range(int(sys.argv[2])):
    folder = root / f"{number // 1000:04d}"
    if number % 1000 == 0:
        folder.mkdir()
    (folder / f"{number:07d}.txt").write_text(str(number))
EOF
: > "$work/empty.ndjson"
"$engine" scan --root "$work/library" --manifest "$work/empty.ndjson" > "$work/manifest.ndjson"
start=$EPOCHREALTIME
"$engine" scan --root "$work/library" --manifest "$work/manifest.ndjson" > "$work/second.ndjson"
seconds="$(since "$start")"
unchanged="$(grep -c '"change":"unchanged"' "$work/second.ndjson" || true)"
check "scan, unchanged files" "$unchanged" at-least "$scan_files"
check "scan $scan_files unchanged, seconds" "$seconds" at-most 60

# --- the hostile corpus: a typed exit code, within the time limit -------------------------------
for name in truncated.pdf encrypted.pdf bomb.docx many_pages.pdf; do
    input="$root/tests/fixtures/docs/hostile/$name"
    start=$EPOCHREALTIME
    code=0
    answer="$("$engine" store --store "$work/store" --input "$input")" || code=$?
    if ((code == 0)); then
        sha="$(field sha256 <<< "$answer")"
        "$engine" analyze --store "$work/store" --sha256 "$sha" --recipe 1 > /dev/null || code=$?
    fi
    seconds="$(since "$start")"
    check "$name, exit code" "$code" at-least 3
    check "$name, exit code" "$code" at-most 4
    check "$name, seconds" "$seconds" at-most 300
done

exit "$failed"
