# Phase-0 spike results (plan §11.5)

Run 2026-12-23 by the phase-1 coordinator on the project server (48 threads, Xeon E5-2680 v3), one process per file,
under `systemd-run --scope -p MemoryMax=16G -p CPUQuota=800% nice -n 19`. Inputs: `report.pdf`, `invoice.pdf`,
`rotated.pdf` from `tests/fixtures/docs/`, a 500-page PDF made from `report.pdf`, and the 30 GovDocs1 files of the
`spike` set in `tests/corpus/govdocs1.tsv` (34 PDFs, 890 pages). Scripts: `scripts/spike/engine_vs_pypdfium.py` and
`scripts/spike/xberg_probe.py`; prototype `engine/papers_spike` built with `cargo build --release --locked`.
The prototype and its comparison script were removed after the spike (they are in the git history).

## (a) Rust prototype against (b) pypdfium2

| Implementation | Work | Files | Failed | Pages | Pages/s | Pages/s (wall) | Peak MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| rust | geometry | 34 | 0 | 890 | 224.1 | 190.5 | 44 |
| pypdfium2 | geometry | 34 | 0 | 890 | 62.7 | 29.4 | 69 |
| rust | images | 34 | 0 | 890 | 5.1 | 5.1 | 48 |
| pypdfium2 | images | 34 | 0 | 890 | 11.1 | 9.3 | 76 |

- Speed ratio Rust/Python: geometry **3.57**, geometry + page images and thumbnails **0.46**.
- Highlight fidelity against the PDF.js 6.5.438 text layer (20 first pages, 6 802 words): mean cover 0.995; 99.85 % of
  PDFium word boxes lie at least half inside a PDF.js text box.
- PDFium: Rust `chromium/8179` (pinned in `scripts/fetch_pdfium.sh`); pypdfium2 bundles 8216.

Why the image path is slow in the prototype: `write_jpeg` renders each page twice through PDFium (1200 px and
320 px) and encodes with the `image` crate's pure-Rust JPEG encoder, where the baseline saves through PIL
(libjpeg-turbo). Neither side reaches the §11.4 target (≥ 15 pages/s with images).

## (c) xberg 1.5.5

41 inputs (11 synthetic fixtures of every kind, 30 GovDocs1 files): 36 extracted, 5 GovDocs1 PDFs failed. **No chunk
page span and no element carried a box on any file** (0 of 794 spans, 0 of 6 191 elements), with the configuration
the 1.5.5 type stubs give (`result_format="element_based"`, `PageConfig(extract_pages=True)`). Fast (0.02-2.5 s per
file, 65-320 MiB), but without boxes it cannot anchor a citation.

## Decision (gate of §11.5)

- **`analyze` stays in Rust.** The gate asks for 1.5× on geometry and images *or* clearly lower memory: geometry is
  3.6× and peak memory is about 40 % lower; fidelity is what the viewer needs. Store, scan and mail stay in Rust in
  any case.
- **The image path must be fixed in `papers_pdf`/`papers_image`** (lane E, phase 1): render once at 1200 px, make the
  thumbnail by downscaling that bitmap with `fast_image_resize`, and choose the JPEG encoder by measurement.
  `scripts/bench_engine.sh` reports images pages/s, and wave 1 checks the §11.4 target.
- **xberg is not adopted**: it gives no positions, so it covers neither analysis nor chunk anchors.
- Docling was not part of these two scripts. Its numbers come from the wave-1 e2e and corpus runs.
