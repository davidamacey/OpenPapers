#!/usr/bin/env python3
r"""Phase-0 spike: PDF analysis by the Rust prototype against the same work with pypdfium2.

usage (from the repository root):
    scripts/fetch_pdfium.sh
    (cd engine && cargo build --release -p papers_spike)
    npm install --prefix .claude/tmp/spike/pdfjs pdfjs-dist@6.5.438     # for the fidelity column
    .venv/bin/python scripts/spike/engine_vs_pypdfium.py \
        --engine <target>/release/papers-spike \
        --pdfjs .claude/tmp/spike/pdfjs/node_modules/pdfjs-dist

Inputs: the born-digital synthetic PDFs, a 500-page PDF made from the handbook, and the GovDocs1
files of the manifest's ``spike`` set. Each implementation runs one process per file, twice: text
geometry alone, and geometry with 1200 px page images and 320 px thumbnails. Reported per
implementation: pages per second (inside the process, and wall time including its start) and peak
resident memory. Fidelity: the share of PDFium word boxes on 20 first pages that lie at least half
inside the boxes of the PDF.js text layer, which is what a highlight is drawn over in the viewer.

The baseline uses the PDFium that pypdfium2 bundles, the prototype the pinned one of
``scripts/fetch_pdfium.sh``; both versions are printed. Results go to ``--out`` (``results.json``
and a Markdown table on stdout) for ``docs/design/spike_results.md``.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pikepdf
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts import corpus_manifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/docs"
PAGE_WIDTH = 1200
THUMB_WIDTH = 320
JPEG_QUALITY = 80
LARGE_PAGES = 500
FIDELITY_PAGES = 20
TIMEOUT_S = 300
GATE_RATIO = 1.5
MOSTLY_COVERED = 0.5
Box = list[float]


@dataclass
class Run:
    """One process over one file."""

    file: str
    ok: bool
    pages: int = 0
    elapsed_s: float = 0.0
    wall_s: float = 0.0
    peak_rss_kib: int = 0
    error: str = ""


def peak_rss_kib() -> int:
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    return 0


def glyph_words(textpage: pdfium.PdfTextPage) -> tuple[int, list[dict[str, Any]]]:
    """The words of one page, grouped as the prototype groups them (``words.rs``)."""
    words: list[dict[str, Any]] = []
    count = 0
    is_open = False
    for index in range(textpage.count_chars()):
        value = chr(pdfium_c.FPDFText_GetUnicode(textpage.raw, index))
        box = list(textpage.get_charbox(index, loose=True))
        count += 1
        if value.isspace() or not value.isprintable():
            is_open = False
            continue
        last = words[-1]["b"] if words else None
        if is_open and last and last[1] < box[3] and box[1] < last[3]:
            words[-1]["t"] += value
            words[-1]["b"] = [
                min(last[0], box[0]),
                min(last[1], box[1]),
                max(last[2], box[2]),
                max(last[3], box[3]),
            ]
        else:
            words.append({"t": value, "b": box})
        is_open = True
    return count, words


def baseline(source: Path, out: Path, *, images: bool) -> dict[str, Any]:
    """The prototype's work done with pypdfium2."""
    started = time.perf_counter()
    document = pdfium.PdfDocument(source)
    out.mkdir(parents=True, exist_ok=True)
    pages = []
    for index in range(len(document)):
        page = document[index]
        width, height = page.get_size()
        textpage = page.get_textpage()
        chars, words = glyph_words(textpage)
        textpage.close()
        if images:
            for name, target in (("page", PAGE_WIDTH), ("thumb", THUMB_WIDTH)):
                picture = page.render(scale=target / width).to_pil().convert("RGB")
                picture.save(out / f"{name}-{index + 1}.jpg", quality=JPEG_QUALITY)
        rotation = page.get_rotation()
        pages.append(
            {
                "n": index + 1,
                "w_pt": width,
                "h_pt": height,
                "rotation": rotation,
                "chars": chars,
                "words": words,
            }
        )
        page.close()
    document.close()
    elapsed = time.perf_counter() - started
    return {"pages": pages, "elapsed_s": elapsed, "peak_rss_kib": peak_rss_kib()}


def run(command: list[str], source: Path) -> tuple[Run, dict[str, Any] | None]:
    started = time.perf_counter()
    try:
        done = subprocess.run(command, capture_output=True, timeout=TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired:
        return Run(source.name, ok=False, error="timeout"), None
    wall = time.perf_counter() - started
    if done.returncode != 0:
        message = done.stderr.decode(errors="replace").strip().splitlines()
        return Run(source.name, ok=False, error=message[-1] if message else "failed"), None
    report = json.loads(done.stdout)
    measured = Run(
        source.name,
        ok=True,
        pages=len(report["pages"]),
        elapsed_s=report["elapsed_s"],
        wall_s=wall,
        peak_rss_kib=report["peak_rss_kib"] or 0,
    )
    return measured, report


def summary(runs: list[Run]) -> dict[str, float]:
    good = [r for r in runs if r.ok]
    pages = sum(r.pages for r in good)
    return {
        "files": len(good),
        "failed": len(runs) - len(good),
        "pages": pages,
        "pages_per_s": pages / max(sum(r.elapsed_s for r in good), 1e-9),
        "pages_per_s_wall": pages / max(sum(r.wall_s for r in good), 1e-9),
        "peak_rss_mib": max((r.peak_rss_kib for r in good), default=0) / 1024,
    }


def inside_share(word: Box, items: list[Box]) -> float:
    """How much of a word's box the text-layer boxes cover (capped at the whole box)."""
    area = (word[2] - word[0]) * (word[3] - word[1])
    if area <= 0:
        return 1.0
    covered = sum(
        max(0.0, min(word[2], item[2]) - max(word[0], item[0]))
        * max(0.0, min(word[3], item[3]) - max(word[1], item[1]))
        for item in items
    )
    return min(covered / area, 1.0)


def fidelity(pdfjs: Path, reports: dict[Path, dict[str, Any]]) -> dict[str, float]:
    node = shutil.which("node")
    if node is None:
        raise SystemExit("engine_vs_pypdfium: node is needed for --pdfjs")
    chosen = list(reports)[:FIDELITY_PAGES]
    helper = Path(__file__).with_name("pdfjs_boxes.mjs")
    done = subprocess.run(
        [node, str(helper), str(pdfjs.resolve()), *map(str, chosen)],
        capture_output=True,
        timeout=TIMEOUT_S,
        check=True,
    )
    boxes: dict[str, list[Box]] = json.loads(done.stdout)
    shares = [
        inside_share(word["b"], boxes[str(path)])
        for path in chosen
        for word in reports[path]["pages"][0]["words"]
    ]
    if not shares:
        raise SystemExit("engine_vs_pypdfium: no words to compare")
    return {
        "pages": len(chosen),
        "words": len(shares),
        "mean_cover": sum(shares) / len(shares),
        "words_half_covered": sum(share >= MOSTLY_COVERED for share in shares) / len(shares),
    }


def large_pdf(out: Path) -> Path:
    """A 500-page PDF: the handbook's pages over and over."""
    target = out / f"handbook-{LARGE_PAGES}.pdf"
    with pikepdf.open(FIXTURES / "report.pdf") as source, pikepdf.new() as large:
        while len(large.pages) < LARGE_PAGES:
            large.pages.extend(source.pages[: LARGE_PAGES - len(large.pages)])
        large.save(target)
    return target


def table(results: dict[str, Any]) -> str:
    lines = [
        "| Implementation | Work | Files | Failed | Pages | Pages/s | Pages/s (wall) | Peak MiB |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, row in results["measured"].items():
        implementation, work = name.split(":")
        lines.append(
            f"| {implementation} | {work} | {row['files']} | {row['failed']} | {row['pages']} "
            f"| {row['pages_per_s']:.1f} | {row['pages_per_s_wall']:.1f} "
            f"| {row['peak_rss_mib']:.0f} |"
        )
    for work in ("geometry", "images"):
        ratio = (
            results["measured"][f"rust:{work}"]["pages_per_s"]
            / results["measured"][f"pypdfium2:{work}"]["pages_per_s"]
        )
        verdict = "meets" if ratio >= GATE_RATIO else "is below"
        lines.append(f"\nRust/Python speed, {work}: {ratio:.2f} ({verdict} the {GATE_RATIO} gate)")
    if fidelity_row := results.get("fidelity"):
        lines.append(f"\nFidelity against PDF.js: {json.dumps(fidelity_row)}")
    lines.append(f"\nPDFium: {json.dumps(results['pdfium'])}")
    return "\n".join(lines) + "\n"


def measure(args: argparse.Namespace) -> dict[str, Any]:
    out: Path = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    inputs = [FIXTURES / name for name in ("report.pdf", "invoice.pdf", "rotated.pdf")]
    inputs += [large_pdf(out), *corpus_manifest.files("spike", args.corpus)]
    measured: dict[str, Any] = {}
    reports: dict[Path, dict[str, Any]] = {}
    runs_by_name: dict[str, list[Run]] = {}
    for work in ("geometry", "images"):
        flag = ["--geometry-only"] if work == "geometry" else []
        for implementation in ("rust", "pypdfium2"):
            runs = []
            for number, source in enumerate(inputs):
                pages_dir = out / implementation / work / str(number)
                if implementation == "rust":
                    command = [str(args.engine), str(args.library), str(source), str(pages_dir)]
                else:
                    command = [sys.executable, __file__, "--baseline", str(source), str(pages_dir)]
                result, report = run(command + flag, source)
                runs.append(result)
                if report and implementation == "rust" and work == "geometry":
                    reports[source] = report
                shutil.rmtree(pages_dir, ignore_errors=True)
            runs_by_name[f"{implementation}:{work}"] = runs
            measured[f"{implementation}:{work}"] = summary(runs)
    version_file = Path(args.library).parent / "VERSION"
    results: dict[str, Any] = {
        "measured": measured,
        "pdfium": {
            "rust": " ".join(version_file.read_text(encoding="utf-8").split()),
            "pypdfium2": str(pdfium.PDFIUM_INFO),
        },
        "runs": {name: [asdict(r) for r in runs] for name, runs in runs_by_name.items()},
    }
    if args.pdfjs:
        results["fidelity"] = fidelity(args.pdfjs, reports)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--baseline", nargs=2, type=Path, metavar=("PDF", "OUT"))
    parser.add_argument("--geometry-only", action="store_true")
    parser.add_argument("--engine", type=Path, help="the built papers-spike binary")
    parser.add_argument("--library", type=Path, default=ROOT / ".claude/tmp/pdfium/lib")
    parser.add_argument("--pdfjs", type=Path, help="an installed pdfjs-dist folder")
    parser.add_argument("--corpus", type=Path, default=corpus_manifest.corpus_dir())
    parser.add_argument("--out", type=Path, default=ROOT / ".claude/tmp/spike")
    args = parser.parse_args()
    if args.baseline:
        source, out = args.baseline
        json.dump(baseline(source, out, images=not args.geometry_only), sys.stdout)
        return 0
    if args.engine is None or not args.engine.is_file():
        parser.error("--engine must name the built papers-spike binary")
    results = measure(args)
    (args.out / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
