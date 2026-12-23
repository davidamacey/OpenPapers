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
| POST | `/v1/ask` | Ask | none |
| GET | `/v1/documents` | List documents | none |
| GET | `/v1/documents/{document_id}` | Get document | none |
| PATCH | `/v1/documents/{document_id}` | Change document | none |
| DELETE | `/v1/documents/{document_id}` | Delete document | none |
| GET | `/v1/documents/{document_id}/email` | Get email | none |
| GET | `/v1/documents/{document_id}/events` | Document events | none |
| GET | `/v1/documents/{document_id}/file` | Get file | none |
| POST | `/v1/documents/{document_id}/links` | Create link | none |
| GET | `/v1/documents/{document_id}/pages` | List pages | none |
| GET | `/v1/documents/{document_id}/pages/{page_no}/image` | Get page image | none |
| POST | `/v1/documents/{document_id}/reprocess` | Reprocess document | none |
| POST | `/v1/documents/{document_id}/restore` | Restore document | none |
| GET | `/v1/documents/{document_id}/shares` | List shares | none |
| POST | `/v1/documents/{document_id}/shares` | Add share | none |
| DELETE | `/v1/documents/{document_id}/shares` | Remove share | none |
| GET | `/v1/documents/{document_id}/versions` | List versions | none |
| POST | `/v1/documents/{document_id}/versions` | Add version | none |
| GET | `/v1/links` | List links | none |
| DELETE | `/v1/links/{link_id}` | Revoke link | none |
| GET | `/v1/me` | Me | none |
| GET | `/v1/public/links/{token}/document` | Get linked document | none |
| GET | `/v1/public/links/{token}/file` | Get linked file | none |
| POST | `/v1/public/links/{token}/open` | Open link | none |
| GET | `/v1/public/links/{token}/pages/{page_no}/image` | Get linked page image | none |
| GET | `/v1/search` | Search | none |
| GET | `/v1/service/whoami` | Whoami | none |
| POST | `/v1/session` | Sign in | none |
| DELETE | `/v1/session` | Sign out | none |
| POST | `/v1/session/gate` | Sign in from gate | none |
| GET | `/v1/sources` | List sources | none |
| POST | `/v1/sources` | Add source | none |
| PATCH | `/v1/sources/{source_id}` | Change source | none |
| POST | `/v1/sources/{source_id}/scan` | Scan source | none |
| GET | `/v1/status` | Pipeline status | none |
| GET | `/v1/suite/assets` | List suite assets | none |
| GET | `/v1/suite/assets/{asset_id}` | Get suite asset | none |
| GET | `/v1/suite/assets/{asset_id}/thumbnail` | Get suite thumbnail | none |
| GET | `/v1/suite/deleted` | List suite deleted | none |
| GET | `/v1/tag-rules` | List tag rules | none |
| POST | `/v1/tag-rules` | Add tag rule | none |
| PATCH | `/v1/tag-rules/{rule_id}` | Change tag rule | none |
| DELETE | `/v1/tag-rules/{rule_id}` | Delete tag rule | none |
| GET | `/v1/tags` | List tags | none |
| POST | `/v1/tags` | Add tag | none |
| PATCH | `/v1/tags/{tag_id}` | Change tag | none |
| DELETE | `/v1/tags/{tag_id}` | Delete tag | none |
| POST | `/v1/uploads` | Upload | none |
