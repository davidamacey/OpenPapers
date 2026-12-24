---
sidebar_position: 8
---

# Trash and versions

## Trash

**Move to trash** is in the details beside a document, for its owner and for administrators. A
document in the trash is gone from the library, search and Ask, and its share links end. **Restore** on
the Trash page brings it back.

After 30 days in the trash a document is removed for good, in a clean-up that runs every night: its
record, its text, its page images and its shares. It cannot be restored after that.

### What happens to the original files

By default the copy of the file that OpenPapers stored is **kept** in the store, under `blobs/`, even
though no document shows it any more.

An administrator can change that on the **Settings** page: **Also delete the original file when a
document leaves the trash for good**. It is off until somebody turns it on. With it on:

- The stored copy is deleted by the nightly clean-up, together with the rest of the document.
- A copy that anything else still uses is kept: another person's document, an older version, an
  attachment or a file of a library folder.
- Files in mounted library folders are never deleted. OpenPapers only removes its own link to such a
  file, and only the copies it stored are removed.
- It applies from the next clean-up. Copies of documents that were removed before stay.
- Only the store is cleaned: a file in a scanner folder's `done/` and a message in a mailbox stay
  where they are.
- A deleted file cannot be brought back, not even by restoring an earlier database dump. Only your own
  backup of the store still has it.

If the worker stops in the middle of a clean-up, or a file cannot be deleted, a copy stays behind in
the store. Nothing that is still in use is removed because of it.

## Versions

A document can hold more than one content, for example a renewed policy. The details list the versions
once there is more than one. Adding a version works through the [API](../reference/api.md); a button
for it is **coming in phase 2**.

Uploading a file you already have is reported, not refused. Finding near-duplicates, such as two scans
of one paper, is **coming in phase 2**.
