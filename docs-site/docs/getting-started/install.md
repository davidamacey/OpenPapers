---
sidebar_position: 1
---

# Install

You need Docker with Compose, `curl`, and the Docker network that Docling, Tika and OpenProcessor are
on (`OPENPAPERS_HEARTH_NETWORK`).

```bash
cp .env.example .env                       # then edit it
scripts/make_secrets.sh                    # random secrets, never printed
scripts/fetch_embed_model.sh               # the model folder must exist
mkdir -p "<your store folder>/staging"     # the folder OPENPAPERS_STORE_DIR names
docker compose up -d --build
```

The page is on port 5873 and the API on port 5874, both on `127.0.0.1` only unless you change
`OPENPAPERS_BIND` (the API always stays on this server). Every setting is in the
[configuration reference](../reference/configuration.md).
