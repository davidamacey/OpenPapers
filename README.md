# OpenPapers

Store, view, share, search and ask about your household documents on your own server. PDFs, Office
files, scans and photos become something you can search by meaning and ask about, with every answer
pointing at the page and place it came from.

**State: the skeleton.** The repository, its checks, the containers and an empty web page exist.
Uploading, viewing, search and Ask are not built yet. The design and the phases are in
[`docs/design/00_plan.md`](docs/design/00_plan.md).

## Start

You need Docker with Compose, and the Docker network that Docling, Tika and OpenProcessor are on.

```bash
cp .env.example .env                       # then edit it
scripts/make_secrets.sh                    # random secrets, never printed
scripts/fetch_embed_model.sh               # the model folder must exist
mkdir -p "<your store folder>/staging"     # the folder OPENPAPERS_STORE_DIR names
docker compose up -d --build
```

The page is then on `http://127.0.0.1:5873`. More in `docs-site/`.

OpenPapers holds private papers and is meant for a home network: do not expose it to the internet.

## Licence

AGPL-3.0-or-later ([`LICENSE`](LICENSE)). Third-party notices are in
[`ATTRIBUTION.md`](ATTRIBUTION.md) and [`NOTICE`](NOTICE).
