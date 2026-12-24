---
sidebar_position: 6
---

# Upgrading

[Back up](../operations/backup-restore.md) the database and the store first, then:

```bash
git pull
docker compose up -d --build
```

The `migrate` service brings the database up to date before the API and the worker start. Read the
[changelog](https://github.com/davidamacey/OpenPapers/blob/main/CHANGELOG.md) for changes that need
something from you. `scripts/make_secrets.sh` can be run again at any time: it keeps the files that
exist and creates the ones a new version needs.
