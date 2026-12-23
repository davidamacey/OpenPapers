---
sidebar_position: 2
---

# Testing

Every test file belongs to a tier in `scripts/guards/tiers.toml`, and `scripts/wave.sh` runs them.

| Command | Runs |
| --- | --- |
| `.venv/bin/pytest` | unit and contract tests |
| `scripts/wave.sh engine` | the Rust tests |
| `scripts/wave.sh db` | migrations, repositories and query plans on a throw-away PostgreSQL |
| `scripts/wave.sh e2e` | the browser flow against throw-away containers |
| `scripts/wave.sh corpus` | the public GovDocs1 sample through a running stack |

`tests/fixtures/docs/` holds synthetic documents written by `scripts/make_fixtures.py`. The GovDocs1
files (public-domain US government works from [Digital Corpora](https://digitalcorpora.org/corpora/file-corpora/files/))
are not in the repository; `tests/corpus/govdocs1.tsv` names them with their checksums.
