#!/usr/bin/env python3
"""Turn a few GovDocs1 PDFs into scans, keeping their text layer as the ground truth for OCR.

usage: scripts/make_scan_fixtures.py [--corpus FOLDER] [--out FOLDER]

For each file of the manifest's ``scan`` set, below ``.claude/tmp/fixtures/<name>/``:
``page-<n>.png`` (a noisy grey picture of the page), ``scan.pdf`` (those pictures, no text layer)
and ``truth-<n>.txt`` (the text the original page holds). Nothing here is committed.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import corpus_manifest

DEFAULT_OUT = corpus_manifest.ROOT / ".claude/tmp/fixtures"
SCAN_DPI = 150
MAX_PAGES = 3


def scan(source: Path, out: Path) -> int:
    """Write the pictures, the image-only PDF and the truth of one file; return its page count."""
    out.mkdir(parents=True, exist_ok=True)
    noise = np.random.default_rng(seed=1)
    pictures = []
    document = pdfium.PdfDocument(source)
    for index in range(min(len(document), MAX_PAGES)):
        page = document[index]
        text = page.get_textpage().get_text_range()
        (out / f"truth-{index + 1}.txt").write_text(text, encoding="utf-8")
        rendered = page.render(scale=SCAN_DPI / 72).to_pil().convert("L")
        pixels = np.asarray(rendered, dtype=np.float32) - 8
        pixels = np.clip(pixels + noise.normal(0, 9, pixels.shape), 0, 255)
        picture = Image.fromarray(pixels.astype(np.uint8))
        picture.save(out / f"page-{index + 1}.png")
        pictures.append(picture)
    document.close()
    pictures[0].save(
        out / "scan.pdf", save_all=True, append_images=pictures[1:], resolution=SCAN_DPI
    )
    return len(pictures)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--corpus", type=Path, default=corpus_manifest.corpus_dir())
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    try:
        sources = corpus_manifest.files("scan", args.corpus)
    except corpus_manifest.CorpusError as error:
        sys.stderr.write(f"make_scan_fixtures: {error}\n")
        return 1
    for source in sources:
        folder = args.out / source.stem
        pages = scan(source, folder)
        sys.stdout.write(f"{folder}: {pages} page(s)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
