---
sidebar_position: 2
---

# Install

```bash
cp .env.example .env                       # then edit it
scripts/make_secrets.sh                    # random secrets, never printed
mkdir -p models store/staging backups      # the default folders; .env may name others
scripts/fetch_embed_model.sh               # the pinned embedding model, checked by hash
docker compose up -d --build
```

The folders the containers mount must exist: a missing one stops the start instead of being created.

The page is on port 5873 and the API on port 5874, both on `127.0.0.1` only unless you change
`OPENPAPERS_BIND` (the API always stays on this server). Then [make the first account](first-run.md).

## Without Hearth

Docling, for headings and tables, and Tika are expected on the Docker network that
`OPENPAPERS_HEARTH_NETWORK` names (default `run_openwebui_oi_net`, Hearth's). A server without Hearth
creates that network once, empty, and runs its own Docling and Tika on the processor:

```bash
docker network create run_openwebui_oi_net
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
