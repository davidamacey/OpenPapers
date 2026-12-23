# OpenPapers

Store, view, share, search and ask about your household documents on your own server. PDFs, Office
files, scans and photos become something you can search by meaning and ask about, with every answer
pointing at the page and place it came from.

**State: in development, no release yet.** Upload, processing, viewing, search, Ask and sharing are
the first phase. The design and the phases are in [`docs/design/00_plan.md`](docs/design/00_plan.md).

Documents stay on your server. Only pressing Ask sends anything out: the question and up to ten short
passages the asker may read, to Anthropic, never from a document tagged `sensitive`.

## Start

You need Docker with Compose. Docling and Tika are expected on an existing Docker network (the one
Hearth uses); without it, add `-f docker-compose.yaml -f compose/extractors.yaml` to every
`docker compose` command.

```bash
cp .env.example .env                       # then edit it
scripts/make_secrets.sh                    # random secrets, never printed
scripts/fetch_embed_model.sh               # the model folder must exist
mkdir -p "<your store folder>/staging"     # the folder OPENPAPERS_STORE_DIR names
mkdir -p "<your store folder>/../backups"  # the nightly database dumps go here
docker compose up -d --build
```

Then make an account and open `http://127.0.0.1:5873`:

```bash
docker compose exec api python scripts/add_person.py --help
```

More in the [documentation](docs-site/docs/intro.md).

OpenPapers holds private papers and is meant for a home network: do not expose it to the internet.

## Licence

AGPL-3.0-or-later ([`LICENSE`](LICENSE)). Third-party notices are in
[`ATTRIBUTION.md`](ATTRIBUTION.md) and [`NOTICE`](NOTICE).
