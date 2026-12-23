---
sidebar_position: 4
---

# Graphics card

None is needed. Text embeddings, page rendering and reading scans with Tesseract run on the processor.

- **Docling**, for headings and tables, uses a card if the server it runs on has given it one.
  OpenPapers sends it one document at a time.
- **Reading scans with OpenProcessor** on its card is **coming in phase 2**. It will be chosen with
  `OPENPAPERS_OCR_ENGINE`; while the card is reserved a scan waits, and after
  `OPENPAPERS_OCR_MAX_WAIT_H` hours Tesseract reads it.

## Respecting a reserved card

On a host that runs OpenSuite's gpu-lease tool, the worker can ask it before a batch of OCR. Set
`OPENPAPERS_GPU_LEASE_TOOL_DIR` (the folder of `gpu_lease.py`) and
`OPENPAPERS_GPU_LEASE_STATE_DIR` (the folder of its leases) in `.env`, and add the overlay:

```bash
docker compose -f docker-compose.yaml -f compose/gpu-lease.yaml up -d
```

The tool is mounted read-only. Its lease folder is mounted writable, because asking takes the tool's
file lock and writes the list back. Set `OPENPAPERS_GPU_LEASE_GID` when that folder belongs to
another group.
