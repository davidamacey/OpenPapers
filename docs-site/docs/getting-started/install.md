---
sidebar_position: 2
---

# Install

```bash
cp .env.example .env                       # then edit it
scripts/make_secrets.sh                    # random secrets, never printed
scripts/fetch_embed_model.sh               # the model folder must exist
mkdir -p "<your store folder>/staging"     # the folder OPENPAPERS_STORE_DIR names
mkdir -p "<your store folder>/../backups"  # the nightly database dumps go here
docker compose up -d --build
```

The folders the containers mount must exist: a missing one stops the start instead of being created.

The page is on port 5873 and the API on port 5874, both on `127.0.0.1` only unless you change
`OPENPAPERS_BIND` (the API always stays on this server). Then [make the first account](first-run.md).

## Without Hearth

Docling, for headings and tables, and Tika are expected on the Docker network that
`OPENPAPERS_HEARTH_NETWORK` names. A server without that network runs its own on the processor:

```bash
docker compose -f docker-compose.yaml -f compose/extractors.yaml up -d --build
```

Use the same two `-f` options with every later `docker compose` command.

## What runs

| Service | What it does |
| --- | --- |
| `web` | the pages you use |
| `api` | the only door to the documents; reads the store, writes only uploads in flight |
| `worker` | processes documents |
| `beat` | starts the periodic jobs |
| `gotenberg` | turns Office files and web pages into PDF, with no route to any network |
| `postgres`, `redis` | database, job queue and sign-in sessions |
| `migrate` | brings the database up to date, then exits |
