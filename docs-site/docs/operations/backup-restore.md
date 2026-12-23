---
sidebar_position: 1
---

# Backup and restore

Three things hold your data. Back up all three.

| What | Where | How |
| --- | --- | --- |
| Database (accounts, titles, shares, text, search index) | the PostgreSQL volume | the nightly dump below |
| Store (your files and the pages made from them) | `OPENPAPERS_STORE_DIR` | copy it with your usual file backup |
| Secrets and settings | `./secrets` and `.env` | copy them somewhere private |

Page images and text positions under `derived/` can be made again from the originals under `blobs/`.

If an administrator has turned on [deleting originals](../using/trash-and-versions.md), a restored
database can name files that the store no longer has. Restore the store from a backup of the same age.

## The nightly dump

At 02:15 UTC the worker runs `pg_dump` in its custom format into the `backups/` folder beside the
store, and keeps the newest 14. The folder must exist before the first start. A dump holds the text of
your documents: protect it like the documents.

**Coming in phase 2:** the backend image does not carry the `pg_dump` program yet. Until it does, the
task logs `database backup failed` and writes nothing. Make a dump by hand:

```bash
docker compose exec -T postgres pg_dump --format=custom -U openpapers openpapers > openpapers.dump
```

A dump on the same disk as the database or the store does not survive the loss of that disk: copy
`backups/` somewhere else too.

## Restore

This replaces the database with the dump. Put the store back first, then stop everything that writes:

```bash
docker compose stop web api worker beat
docker compose exec postgres dropdb -U openpapers openpapers
docker compose exec postgres createdb -U openpapers openpapers
docker compose exec -T postgres pg_restore -U openpapers -d openpapers < openpapers.dump
docker compose up -d
```

Use your own names if you changed `OPENPAPERS_DB_USER` or `OPENPAPERS_DB_NAME`. Try a restore on a
spare machine before you need one.
