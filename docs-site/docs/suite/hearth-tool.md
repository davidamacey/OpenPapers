# The Hearth tool

`integrations/openwebui/openpapers_tools.py` is an Open WebUI workspace tool (id `openpapers`) that lets Hearth's chat look things up in your household documents. It only reads.

## What it can do

| Method | Answer |
| --- | --- |
| `search_documents(query, tag, date_from, date_to)` | Numbered passages with title, page, date, owner and a link that opens the page with the passage highlighted. Each link is also shown as a source under the chat answer. |
| `read_pages(document, pages)` | The text of one document's pages: at most 3 pages and 12 000 characters at a time. |

It sees only what the person asking may read in OpenPapers. An answer over 2 MB is refused, and web addresses inside documents are replaced before the text reaches the chat.

## Settings (valves, admin only)

| Valve | Meaning |
| --- | --- |
| `api_url` | OpenPapers API as Open WebUI reaches it, by default `http://openpapers-api:8000` |
| `public_host` | The host name people type to open OpenPapers, without `https://`. Without it there are no links. |
| `token` | The service token of the `hearth` principal (scopes `search:read` and `docs:read`). A password field. |
| `people` | JSON object from Open WebUI user id to OpenPapers person id, for example `{"<open-webui-user-id>": "<person-uuid>"}` |
| `default_person` | Person id for users without an entry. Empty (the default) refuses them with a sentence that says to ask the admin. |
| `timeout_s` | Seconds to wait for one request (20) |
| `max_results` | Most passages shown at once (8) |

`people` is a valve and never a user valve: a person who could edit it could read as somebody else.

The file next to the tool, `openpapers_tools.valves.json`, holds the same settings with the placeholders `OPENPAPERS_PUBLIC_HOST`, `OPENPAPERS_HEARTH_TOKEN` and `OPENPAPERS_HEARTH_PEOPLE`, filled from the environment when the tool is installed. It never holds a value.

## Install

1. Make a service token for the `hearth` principal, and grant it each person it may read for:

   ```bash
   docker compose exec api python scripts/make_service_token.py create hearth --out /run/hearth/token
   docker compose exec api python scripts/make_service_token.py people
   docker compose exec api python scripts/make_service_token.py grant hearth <person-id>
   ```

   The token is written once into the file named by `--out` (a folder mounted into the `api`
   container), readable by its owner alone; it is never printed.
2. Copy the tool and its valves file into Hearth's tools folder, and fill the three placeholders in Hearth's environment.
3. Give the tool to the adults' group only.
4. Add to the system prompt: "For questions about our documents call `search_documents`, answer only from the passages, and cite them as [title p. N]."

Open WebUI must reach the API over a shared container network.

## Privacy

Hearth's chat runs on Claude, so the passages and pages the tool returns are sent to Anthropic, as with [Ask](../using/ask.md). That happens whenever the chat model calls the tool to answer a question, without a separate button press.

- A search sends up to `max_results` short passages with their titles, pages, dates and owner names.
- Reading pages sends the text of up to 3 pages. For a document of 3 pages or fewer that is the whole document, which Ask never sends.
- Documents marked sensitive are left out. A document that is only *tagged* `sensitive`, and the switch a person has for turning Ask off, can be honoured only by the server; do not install the tool before the service token access does so.

Give the tool only to people whose documents may go to Anthropic this way.
