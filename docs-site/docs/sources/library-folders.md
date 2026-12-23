---
sidebar_position: 2
---

# Library folders

**Coming in phase 2.** Nothing on this page works yet.

A library folder is a folder of files that stays where it is. OpenPapers reads it, never writes to it
and never copies the originals; only page images and text positions go into the store.

- The folders are listed in the file named by `OPENPAPERS_LIBRARIES_CONFIG` and mounted read-only.
- Only document types on an include list are read, so that a mixed folder is not imported whole.
- A scan runs every `OPENPAPERS_SCAN_INTERVAL_S` seconds. A file that did not change is not read
  again.
- A file that was removed moves its document to the trash only after two scans agree.
- The first reading is paced at `OPENPAPERS_BACKFILL_DOCS_PER_HOUR` documents an hour, at low
  priority.
