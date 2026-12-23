#!/usr/bin/env python3
"""Phase-0 spike: are xberg's text, chunks and page boxes enough to replace the plan's chain?

It runs in its own throwaway environment, never the project's:
    python3.12 -m venv .claude/tmp/spike/xberg
    .claude/tmp/spike/xberg/bin/pip install xberg==1.5.5
    .claude/tmp/spike/xberg/bin/python scripts/spike/xberg_probe.py

Inputs: every synthetic document and the GovDocs1 ``spike`` set, one process per file, OCR and the
cache off. Per file: seconds, peak memory, chunks, the share of chunk page spans that carry a box
and of elements that carry coordinates. The plan adopts xberg only if it covers analysis and chunk
anchors with boxes on all fixtures (docs/design/00_plan.md section 11.5). API: the type stubs of
xberg 1.5.5 (``xberg/_xberg.pyi``), https://github.com/xberg-io/xberg
"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts import corpus_manifest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests/fixtures/docs"
TIMEOUT_S = 300


def peak_rss_kib() -> int:
    for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
        if line.startswith("VmHWM:"):
            return int(line.split()[1])
    return 0


def probe(path: Path) -> dict[str, Any]:
    """Extract one file and count what carries a position."""
    # Imported here: only the throwaway environment has it.
    # Only the child processes have it installed; the parent runs without it.
    xberg = importlib.import_module("xberg")

    config = xberg.ExtractionConfig(
        use_cache=False,
        disable_ocr=True,
        result_format="element_based",
        pages=xberg.PageConfig(extract_pages=True),
        chunking=xberg.ChunkingConfig(max_characters=1800, overlap=0),
    )
    started = time.perf_counter()
    result = asyncio.run(xberg.extract(xberg.ExtractInput(kind="uri", uri=str(path)), config))
    elapsed = time.perf_counter() - started
    if not result.results:
        return {"error": "; ".join(str(error) for error in result.errors)}
    document = result.results[0]
    spans = [span for chunk in document.chunks or [] for span in chunk.metadata.page_spans]
    elements = document.elements or []
    return {
        "elapsed_s": elapsed,
        "peak_rss_mib": peak_rss_kib() / 1024,
        "pages": len(document.pages or []),
        "chunks": len(document.chunks or []),
        "page_spans": len(spans),
        "page_spans_with_box": sum(span.bbox is not None for span in spans),
        "elements": len(elements),
        "elements_with_box": sum(e.metadata.coordinates is not None for e in elements),
    }


def probe_in_a_process(path: Path) -> dict[str, Any]:
    try:
        done = subprocess.run(
            [sys.executable, __file__, "--one", str(path)],
            capture_output=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"file": path.name, "error": "timeout"}
    if done.returncode != 0:
        lines = done.stderr.decode(errors="replace").strip().splitlines()
        return {"file": path.name, "error": lines[-1] if lines else "failed"}
    return {"file": path.name, **json.loads(done.stdout)}


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--one", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--corpus", type=Path, default=corpus_manifest.corpus_dir())
    parser.add_argument("--out", type=Path, default=ROOT / ".claude/tmp/spike/xberg.json")
    args = parser.parse_args()
    if args.one:
        json.dump(probe(args.one), sys.stdout)
        return 0
    # PROVENANCE.md and relevance.json describe the documents; they are not documents.
    described = {"PROVENANCE.md", "relevance.json"}
    inputs = sorted(p for p in FIXTURES.iterdir() if p.is_file() and p.name not in described)
    inputs += corpus_manifest.files("spike", args.corpus)
    rows = [probe_in_a_process(path) for path in inputs]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        sys.stdout.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
