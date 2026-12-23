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
