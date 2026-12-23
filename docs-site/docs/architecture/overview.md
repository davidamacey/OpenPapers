---
sidebar_position: 1
---

# Overview

| Part | What it does |
| --- | --- |
| `web` | SvelteKit pages; calls the API from the server side |
| `api` | FastAPI: the only door to the documents |
| `postgres` | PostgreSQL 18 with VectorChord: documents, access rules, full text and vectors |
| `redis` | Job queue and sessions |
| `papers-engine` | Rust command line for the per-byte and per-page work |

One rule shapes the design: every document gets a view PDF, so that viewing, page images, text
positions, search results and citations all speak of a page and a rectangle on it.

The plan with every decision is in the repository, `docs/design/00_plan.md`.
