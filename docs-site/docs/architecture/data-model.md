---
sidebar_position: 4
---

# Data model

Processing belongs to a **blob** (the content of a file) and access belongs to a **document** (a
person's file). Two people who upload the same file share one blob and its pages and passages, and
each sees only their own document.

| Table | Holds |
| --- | --- |
| `person`, `team`, `team_member` | who signs in, and Family and Kids |
| `blob`, `page`, `chunk`, `chunk_embedding`, `processing_run` | content and what processing made of it |
| `document`, `document_version` | a person's file and its versions |
| `doc_reader` | every (person, document) that may be read |
| `share`, `share_link` | what was shared, and links with an expiry |
| `audit_event` | who viewed, shared and deleted what |

`doc_reader` is the whole of access control: it is recomputed when owner, visibility, shares or group
members change, and every list, search, page, file and Ask query joins it.
