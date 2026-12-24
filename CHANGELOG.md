# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2026-12-24

The first images on Docker Hub (`davidamacey/openpapers-api`, `-web`, `-postgres`, `-gotenberg`).

### Fixed

- OCR through OpenProcessor reaches it on its own port (8000) inside the Docker network by default; 4603
  is only its host port.
- A new install works without Hearth: the install guide creates the Docker network the stack joins,
  and the host folders default to `./store`, `./backups` and `./models` in the checkout.

### Added

- The documentation site, published to GitHub Pages, with the landing page of the other Open* sites.

## [0.1.0] - 2026-12-24

### Added

- The web app takes the shell, design tokens and look of the suite's apps (OpenAudio,
  OpenSpeakers): a sidebar, a dense library grid, search hits beside their page crop, and an
  inspector panel next to the viewer. A test holds the source to the design rules.
- A demo stack with the public GovDocs1 sample (`scripts/demo.sh`), on Hearth's Docling and Tika,
  that can be opened from the local network; loading it is the end-to-end check on real files.
- OCR through OpenProcessor waits only while every card it may use is reserved
  (`OPENPAPERS_OPENPROCESSOR_GPUS`, default `1,2`; card 0 is kept for Docling).
- A household setting, off by default, that an administrator turns on in the settings to delete the
  stored original files when the trash is purged. A file anything else still uses is kept, and files
  in mounted library folders are never deleted. The trash page says which applies.
- The skeleton: API with `/healthz` and stubbed routes, settings, an empty web page, the compose
  stack, the engine workspace, synthetic test documents, the GovDocs1 file list, the phase-0 spike
  scripts, the guards, hooks and CI, and the documentation site.
- The processing services: worker, scheduler and a Gotenberg with no network route, and optional
  Docling and Tika services for installs without Hearth.
- The api image holds the Rust engine, PDFium, Tesseract, Ghostscript and libheif.
- Fake services for the browser tests, a benchmark step in the test wave, a check that the engine's
  schemas are current, and a scan of the pinned Gotenberg image.
- Documentation pages for installing, using, the architecture and development.
- Library folders indexed in place, a scanner folder, e-mail in over IMAP with filing rules, and
  their admin page.
- Tags and tag rules (any, all, exact, regex, fuzzy), tags at upload and on a document, tag and year
  filters in the library, document dates read from the text, and a page of documents that look alike
  with "newer version of".

### Changed

- The image scan fails only on HIGH and CRITICAL findings that have a published fix; accepted
  findings carry an expiry date. Gotenberg is built with Debian's security updates.
- Spreadsheets skip Docling's layout: their printout has none worth reading, and their grid is
  what the viewer shows.
- Behind the gate, the web joins the gate's own network for OpenPapers, `gate_openpapers`.
- CI checks the search query plans on 250,000 chunks; the full test round keeps two million.
- Word search ranks by BM25 with pg_textsearch 1.6.1 (in the `openpapers-postgres` image, preloaded
  next to VectorChord): a common word no longer reads every chunk it is in (p95 about 150 ms at two
  million chunks, from up to 20 s). Plain words return the passages with any of them, those with all
  of them first; quoted phrases, `-word` and `or` still match exactly, through PostgreSQL's word
  index. Heading and text are ranked as one field. The upgrade (`0006_chunk_bm25`) builds the index
  once; the database must be started from the new image first.

### Fixed

- A web page that starts with blank lines is read as HTML, not plain text.
- The library asks for a card's thumbnail only once the document is ready.
- Search's type filters use the library's names (PDF, not Pdf).
- The demo replaces token files left by an earlier demo.
- The test wave's benchmark step migrates and seeds its database, settles it as a running one
  would be (vacuum, the vector index built for its rows) and finds the backend's modules.

### Known limits

Measured at two million passages on a 2014 Xeon under shared load: a whole search takes p95
640 ms against the 300 ms target (word search alone about 150 ms; vector search about 430 ms), and
storing a file runs at 130 MB/s against 400 MB/s (software SHA-256 on a CPU without SHA
instructions). Embeddings run on the CPU. Images are built for amd64 only.

[Unreleased]: https://github.com/davidamacey/OpenPapers/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/davidamacey/OpenPapers/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/davidamacey/OpenPapers/releases/tag/v0.1.0
