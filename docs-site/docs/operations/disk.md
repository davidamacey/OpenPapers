---
sidebar_position: 5
---

# Disk

| What | Grows with | Size |
| --- | --- | --- |
| `blobs/` in the store | what you add | the files themselves, each content once |
| `derived/` in the store | pages | about 250 KB a page |
| `staging/` in the store | uploads in flight | emptied on its own |
| `backups/` beside the store | the database | 14 dumps |
| PostgreSQL volume | text and search index | on the server's own disk unless `OPENPAPERS_DATA_DIR` says otherwise |

A million pages take about 250 GB of page data. Deleting `derived/` is safe: processing a document
again rebuilds it.
