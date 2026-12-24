---
sidebar_position: 2
---

# Testing

Every test file belongs to a tier in `scripts/guards/tiers.toml`, and `scripts/wave.sh` runs them.

| Command | Runs |
| --- | --- |
| `.venv/bin/pytest` | unit and contract tests |
| `scripts/wave.sh engine` | the Rust tests, with the pinned PDFium |
| `scripts/wave.sh db` | migrations, repositories and query plans on a throw-away PostgreSQL |
| `scripts/wave.sh bench` | the search and engine benchmarks at full size |
| `scripts/wave.sh images` | builds the images and scans them, and the pinned Gotenberg image |
| `scripts/wave.sh e2e` | the browser flow against throw-away containers |
| `scripts/wave.sh corpus` | the public GovDocs1 sample through a running stack |
| `scripts/wave.sh all` | everything but the corpus |

The browser tests use the real engine, Gotenberg and Tesseract, and a fake Docling and a fake model.
They need the embedding weights (`scripts/fetch_embed_model.sh`).

`tests/fixtures/docs/` holds synthetic documents written by `scripts/make_fixtures.py`. The GovDocs1
files (public-domain US government works from [Digital Corpora](https://digitalcorpora.org/corpora/file-corpora/files/))
are not in the repository; `tests/corpus/govdocs1.tsv` names them with their checksums.
