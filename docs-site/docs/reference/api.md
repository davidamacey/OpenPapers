---
sidebar_position: 2
---

# API reference

This page is generated from `contracts/openapi.json` by `scripts/docs_reference.py`. Do not edit it.

Every route of the API, version 0.1.0. The wire format is in
`contracts/openapi.json`. The browser only talks to the web server, which passes calls
on.
Who may call a route is described on the [security page](../architecture/security.md).

| Method | Path | What it does | Query parameters |
| --- | --- | --- | --- |
| GET | `/healthz` | The process is up. | none |
| GET | `/readyz` | 503 until the database, Redis and the store answer. | none |
| POST | `/v1/ask` | The answer as server-sent events: citations, delta, cite, done or error. | none |
| GET | `/v1/documents` | What the person may read, newest first. | `cursor` (optional), `limit` (optional), `scope` (optional), `sort` (optional), `tag` (optional), `kind` (optional), `from` (optional), `to` (optional) |
| GET | `/v1/documents/{document_id}` | One document. | none |
| PATCH | `/v1/documents/{document_id}` | Change the title, date, visibility or sensitive mark. | none |
| DELETE | `/v1/documents/{document_id}` | Move a document to the trash. | none |
| GET | `/v1/documents/{document_id}/email` | Get email | none |
| GET | `/v1/documents/{document_id}/events` | The processing stages as they change, as server-sent ``state`` events. | none |
| GET | `/v1/documents/{document_id}/file` | The original or the view PDF, with Range. | `variant` (optional) |
| POST | `/v1/documents/{document_id}/links` | Create link | none |
| GET | `/v1/documents/{document_id}/pages` | Page sizes, text source and OCR state. | `cursor` (optional), `limit` (optional) |
| GET | `/v1/documents/{document_id}/pages/{page_no}/image` | One page as a JPEG. | `size` (optional) |
| POST | `/v1/documents/{document_id}/reprocess` | Run the processing again. | none |
| POST | `/v1/documents/{document_id}/restore` | Take a document out of the trash. | none |
| GET | `/v1/documents/{document_id}/shares` | Who the document is shared with. | none |
| POST | `/v1/documents/{document_id}/shares` | Share with a person or a team. | none |
| DELETE | `/v1/documents/{document_id}/shares` | Take back the share of one person or team. | `person_id` (optional), `team` (optional) |
| GET | `/v1/documents/{document_id}/text` | The words of at most 3 pages, at most 12,000 characters. | `first` (optional), `last` (optional) |
| GET | `/v1/documents/{document_id}/versions` | The contents the document has held. | `cursor` (optional), `limit` (optional) |
| POST | `/v1/documents/{document_id}/versions` | A new content for the document. | none |
| GET | `/v1/links` | List links | none |
| DELETE | `/v1/links/{link_id}` | Revoke link | none |
| GET | `/v1/me` | The signed-in person. | none |
| GET | `/v1/public/links/{token}/document` | Get linked document | none |
| GET | `/v1/public/links/{token}/file` | Get linked file | none |
| POST | `/v1/public/links/{token}/open` | Open link | none |
| GET | `/v1/public/links/{token}/pages/{page_no}/image` | Get linked page image | none |
| GET | `/v1/search` | Pages that match, best first. | `scope` (optional), `tag` (optional), `kind` (optional), `owner` (optional), `from` (optional), `to` (optional), `document` (optional), `q`, `cursor` (optional), `limit` (optional) |
| GET | `/v1/service/whoami` | The program, its scopes and whom it may act for. | none |
| POST | `/v1/session` | Exchange a name and password for a session token. | none |
| DELETE | `/v1/session` | End the session. | none |
| POST | `/v1/session/gate` | Exchange what the gate says about a visitor for a session token. | none |
| GET | `/v1/sources` | List sources | none |
| POST | `/v1/sources` | Add source | none |
| PATCH | `/v1/sources/{source_id}` | Change source | none |
| POST | `/v1/sources/{source_id}/scan` | Scan source | none |
| GET | `/v1/status` | Pipeline status | none |
| GET | `/v1/suite/assets` | The household's documents, oldest change first. | `updated_since` (optional), `cursor` (optional), `limit` (optional) |
| GET | `/v1/suite/assets/{asset_id}` | One document with its passages. | none |
| GET | `/v1/suite/assets/{asset_id}/thumbnail` | The first page as a small JPEG. | none |
| GET | `/v1/suite/deleted` | Documents to forget, oldest change first. | `since` (optional), `cursor` (optional), `limit` (optional) |
| GET | `/v1/tag-rules` | List tag rules | none |
| POST | `/v1/tag-rules` | Add tag rule | none |
| PATCH | `/v1/tag-rules/{rule_id}` | Change tag rule | none |
| DELETE | `/v1/tag-rules/{rule_id}` | Delete tag rule | none |
| GET | `/v1/tags` | List tags | none |
| POST | `/v1/tags` | Add tag | none |
| PATCH | `/v1/tags/{tag_id}` | Change tag | none |
| DELETE | `/v1/tags/{tag_id}` | Delete tag | none |
| POST | `/v1/uploads` | Add one file; ``keep_both`` adds bytes the person already holds. | `visibility` (optional), `keep_both` (optional) |
