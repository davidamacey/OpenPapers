---
sidebar_position: 1
---

# Requirements

- A Linux server with Docker and Compose. The images are built for `amd64`.
- `curl`, to fetch the embedding weights.
- A folder for the document store, on a disk with room: allow about 250 KB a page for page images,
  thumbnails and text positions, besides the files themselves.
- For headings and tables, a Docling server and, for unusual formats, a Tika server. A server that
  runs Hearth already has both on its Docker network; without it, add the extractor services (see
  [install](install.md)).
- For Ask, an Anthropic API key. Everything else works without one.

No graphics card is needed: text embeddings, page rendering and reading scans with Tesseract all run
on the processor.

The memory limits of the services add up to about 20 GB, most of it for the worker (12 GB) and
PostgreSQL (4 GB). The number of documents processed at once is `OPENPAPERS_WORKER_CPUS`.
