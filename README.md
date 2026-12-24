# OpenPapers

Store, view, share, search and ask about your household documents on your own server. PDFs, Office
files, scans and photos become something you can search by meaning and ask about, with every answer
pointing at the page and place it came from.

**State: 0.1.0, an early release.** Documentation: <https://davidamacey.github.io/OpenPapers/>.
The design and the phases are in [`docs/design/00_plan.md`](docs/design/00_plan.md); what changed and
the known limits are in [`CHANGELOG.md`](CHANGELOG.md).

Documents stay on your server. Only pressing Ask sends anything out: the question and up to ten short
passages the asker may read, to Anthropic, never from a document tagged `sensitive`.

## Start

You need Docker with Compose. Docling and Tika are expected on Hearth's Docker network
(`OPENPAPERS_HEARTH_NETWORK`). Without Hearth, create that network once, empty, and add
`-f docker-compose.yaml -f compose/extractors.yaml` to every `docker compose` command, as below.

```bash
cp .env.example .env                       # then edit it
scripts/make_secrets.sh                    # random secrets, never printed
mkdir -p models store/staging backups      # the default folders; .env may name others
scripts/fetch_embed_model.sh               # the pinned embedding model, checked by hash
docker network create run_openwebui_oi_net # only without Hearth
docker compose -f docker-compose.yaml -f compose/extractors.yaml up -d --build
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
