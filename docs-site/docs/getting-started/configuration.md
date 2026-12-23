---
sidebar_position: 4
---

# Configuration

Settings are environment variables in `.env`, next to `docker-compose.yaml`. `.env.example` lists
every one with what it does; the [configuration reference](../reference/configuration.md) is generated
from it. Secrets are [files](secrets.md), never variables in `.env`.

The ones most people change:

| Variable | Why |
| --- | --- |
| `OPENPAPERS_STORE_DIR` | where the documents are kept |
| `OPENPAPERS_BIND` and `ORIGIN` | to open the page from other computers in the house; change both |
| `OPENPAPERS_WORKER_CPUS` | how much of the server processing may use; a whole number |
| `OPENPAPERS_DOCLING_URL` | empty switches off headings and tables |

An empty service address switches that service off. After a change run `docker compose up -d`.
