---
sidebar_position: 1
---

# Overview

```mermaid
flowchart LR
  B[Browser] --> W[web]
  W -->|server side| A[api]
  A --> PG[(PostgreSQL + VectorChord)]
  A --> R[(Redis)]
  A -->|Ask only| C[Claude API]
  WK[worker] --> PG
  WK --> E[papers-engine]
  WK --> G[Gotenberg]
  WK --> D[Docling]
  WK -->|fallback text| T[Tika]
  E --> N[(document store)]
  A --> N
```

One rule shapes the design: every document gets a view PDF, so that viewing, page images, text
positions, search results and citations all speak of a page and a rectangle on it.

Python orchestrates, mature tools understand documents (Docling, OCRmyPDF, Gotenberg), and a Rust
command line does the per-byte and per-page work.

The plan with every decision is `docs/design/00_plan.md` in the repository.
