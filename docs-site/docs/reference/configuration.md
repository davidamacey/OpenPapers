---
sidebar_position: 1
---

# Configuration reference

This page is generated from the settings class and `.env.example` by `scripts/docs_reference.py`. Do not edit it.

Non-secret settings go in `.env` next to `docker-compose.yaml`. An empty value means the
default. Secrets are files (see [secrets](../getting-started/secrets.md)).

## Web page

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENPAPERS_BIND` | `127.0.0.1` | text | Address the web page listens on. 127.0.0.1 is only this server. |
| `ORIGIN` | `http://127.0.0.1:5873` | text | The address people type to open the page, with scheme and port. Signing in is refused from any other origin, so change it together with OPENPAPERS_BIND. |
| `OPENPAPERS_LOG_LEVEL` | `INFO` | `DEBUG` or `INFO` or `WARNING` or `ERROR` | Log level: DEBUG, INFO, WARNING or ERROR. |

## Folders, users and networks

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENPAPERS_STORE_DIR` | `/mnt/nas/appdata/openpapers/store` | path | Host folder of the document store (originals and derived files). It, its staging/ folder and a backups/ folder beside it (the nightly database dumps) must exist. In the containers it is /store. |
| `OPENPAPERS_LIBRARIES_CONFIG` | `config/libraries.yaml` | path | File that lists the folders indexed in place. |
| `OPENPAPERS_MAIL_CONFIG` | `config/mail.yaml` | path | File that lists the mail folders read over IMAP. |
| `OPENPAPERS_DATA_DIR` | empty | text | Host folder for the Postgres data. Empty: the Docker named volume openpapers_pgdata. |
| `OPENPAPERS_MODELS_DIR` | `/mnt/nas/ai/models/opensuite` | path | Host folder with the embedding weights, mounted read-only. OpenSuite uses the same folder. |
| `OPENPAPERS_SECRETS_DIR` | `./secrets` | text | Host folder with the secret files, mounted read-only. |
| `OPENPAPERS_UID` | `1000` | whole number | User and group the backend containers run as: the owner of the secret files (`id -u`, `id -g`). |
| `OPENPAPERS_GID` | `1000` | whole number | User and group the backend containers run as: the owner of the secret files (`id -u`, `id -g`). |
| `OPENPAPERS_HEARTH_NETWORK` | `run_openwebui_oi_net` | text | Existing Docker network of Hearth, where Docling, Tika and OpenProcessor are. |

## Database and Redis

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENPAPERS_DB_HOST` | `openpapers-postgres` | text | Postgres host name. |
| `OPENPAPERS_DB_PORT` | `5432` | whole number | Postgres port. |
| `OPENPAPERS_DB_NAME` | `openpapers` | text | Database name. Set it before the first start. |
| `OPENPAPERS_DB_USER` | `openpapers` | text | Database user. Set it before the first start. |
| `OPENPAPERS_DB_POOL_SIZE` | `10` | whole number | Connections each process may hold. |
| `OPENPAPERS_DB_POOL_TIMEOUT_S` | `2` | number | Seconds a request waits for a free connection before it is refused. |
| `OPENPAPERS_DB_STATEMENT_TIMEOUT_MS` | `2000` | whole number | Longest a query of a request may run, in milliseconds. |
| `OPENPAPERS_REDIS_URL` | `redis://openpapers-redis:6379/0` | text | Redis of the job queue and the sessions. |

## Sign-in and share links

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENPAPERS_AUTH` | `local` | `local` or `gate` | Who signs people in: local (accounts of this app) or gate (the sign-in gate's headers). |
| `OPENPAPERS_GATE_SECRET_FILE` | `/run/secrets/gate_secret` | path | File with the secret shared with the gate; only used with OPENPAPERS_AUTH=gate. |
| `OPENPAPERS_SIGNOUT_URL` | empty | text | Where "Sign out" goes with the gate: the gate's own sign-out page. Empty: only the app's session ends, and the gate signs the person in again. |
| `OPENPAPERS_SESSION_MAX_AGE_S` | `2592000` | whole number | Seconds a sign-in lasts (30 days). |
| `OPENPAPERS_LINK_MAX_DAYS` | `90` | whole number | Longest life of a share link, in days. |

## Processing

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENPAPERS_WORKER_CPUS` | `6` | whole number | CPUs of the worker, and the number of documents it processes at once. |
| `OPENPAPERS_MAX_UPLOAD_MB` | `512` | whole number | Largest file that can be uploaded, in megabytes. |
| `OPENPAPERS_MAX_PAGES` | `3000` | whole number | Most pages of one document. |
| `OPENPAPERS_DATE_ORDER` | `MDY` | `MDY` or `DMY` | How a date like 03/04/2025 in a document is read: MDY (March 4th) or DMY (3 April). |
| `OPENPAPERS_ENGINE_TIMEOUT_S` | `300` | whole number | Seconds one call of the engine may take. |
| `OPENPAPERS_ENGINE_MEMORY_MB` | `2048` | whole number | Memory one call of the engine may use, in megabytes. |
| `OPENPAPERS_GOTENBERG_URL` | `http://gotenberg:3000` | text | Address of Gotenberg, which turns Office files and web pages into PDF. |
| `OPENPAPERS_DOCLING_URL` | `http://docling:5001` | text | Address of Docling, for headings and tables. Empty: no layout step. |
| `OPENPAPERS_DOCLING_TIMEOUT_S` | `900` | whole number | Seconds Docling may take for one document. |
| `OPENPAPERS_TIKA_URL` | `http://tika:9998` | text | Address of Tika, for formats nothing else reads. Empty: off. |
| `OPENPAPERS_OCR_ENGINE` | `tesseract` | `tesseract` or `openprocessor` | Who reads scans: tesseract (in the worker, CPU) or openprocessor. |
| `OPENPAPERS_OPENPROCESSOR_URL` | `http://openprocessor-api:4603` | text | Address of OpenProcessor, used with OPENPAPERS_OCR_ENGINE=openprocessor. Its key (scope inference only) is the secret file op_inference_key. |
| `OPENPAPERS_OPENPROCESSOR_GPUS` | `1,2` | comma-separated list | The cards OpenProcessor runs OCR on, as `gpu_lease.py status` numbers them (a comma list). OCR waits only while every one is reserved. Not card 0 by default: Docling and Glimmer hold it. |
| `OPENPAPERS_OCR_MAX_WAIT_H` | `12` | number | Hours a scan waits for a reserved graphics card before Tesseract reads it. |
| `OPENPAPERS_GPU_LEASE_STATUS_CMD` | empty | text | Command that prints the GPU reservations as JSON. Empty: no check. With OpenSuite's gpu-lease tool, leave it empty and add compose/gpu-lease.yaml, which sets it and mounts the two folders below. |
| `OPENPAPERS_GPU_LEASE_TOOL_DIR` | empty | text | Host folder of gpu_lease.py, mounted read-only (compose/gpu-lease.yaml). |
| `OPENPAPERS_GPU_LEASE_STATE_DIR` | empty | text | Host folder of the tool's leases (its GPU_LEASE_DIR), mounted writable: asking takes its lock. |
| `OPENPAPERS_GPU_LEASE_GID` | empty | text | Group of that folder (`stat -c %g`) when it is not OPENPAPERS_GID. Empty: OPENPAPERS_GID. |
| `OPENPAPERS_SCAN_INTERVAL_S` | `900` | whole number | Seconds between two scans of the indexed folders. |
| `OPENPAPERS_BACKFILL_DOCS_PER_HOUR` | `600` | whole number | Most documents per hour when a folder is read for the first time. |

## Search and Ask

| Variable | Default | Type | Meaning |
| --- | --- | --- | --- |
| `OPENPAPERS_EMBED_BACKEND` | `fastembed` | `fastembed` or `http` | Who makes the text vectors: fastembed (in the app, CPU) or http (not built yet). |
| `OPENPAPERS_RERANK_BACKEND` | `off` | `off` or `fastembed` or `http` | Who reorders the search results: off, fastembed or http (only off is built). |
| `OPENPAPERS_LOCAL_LLM_URL` | empty | text | Address of a local OpenAI-compatible model server. Empty: off. |
| `OPENPAPERS_LOCAL_LLM_MODEL` | empty | text | Model to ask it for; needed with an address. |
| `OPENPAPERS_FACTS_LLM` | `false` | true or false | Let the local model propose facts of a document (nothing uses it yet). |
| `OPENPAPERS_EMBED_MODEL` | `BAAI/bge-small-en-v1.5` | text | Text embedding model. |
| `OPENPAPERS_EMBED_REVISION` | empty | text | Commit of the model weights: the folder name under the models folder. Empty: the revision that scripts/fetch_embed_model.sh downloads. |
| `OPENPAPERS_SEARCH_CANDIDATES` | `200` | whole number | Candidates taken from each result list. |
| `OPENPAPERS_RRF_K` | `60` | whole number | Constant of the reciprocal rank fusion. |
| `OPENPAPERS_PAGE_SIZE` | `20` | whole number | Results per page. |
| `OPENPAPERS_LLM_MODEL` | `claude-haiku-5-5` | text | Claude model that answers Ask. |
| `OPENPAPERS_LLM_TIMEOUT_S` | `120` | number | Longest a whole answer may take, in seconds. |
| `OPENPAPERS_LLM_FIRST_TOKEN_TIMEOUT_S` | `30` | number | Longest wait for the first word, in seconds. |
| `OPENPAPERS_ASK_MAX_CHUNKS` | `10` | whole number | Passages given to the model for one question. |
| `OPENPAPERS_ASK_CONCURRENCY` | `2` | whole number | Questions answered at the same time. |

## Secret files

Each is a file `secrets/<name>`, read by the containers as `/run/secrets/<name>`. Outside
Docker, set the variable of the same name (`OPENPAPERS_<NAME>`).

| File | Made by | What it is |
| --- | --- | --- |
| `db_password` | `scripts/make_secrets.sh` | Password of the Postgres role. |
| `session_secret` | `scripts/make_secrets.sh` | Key of the sign-in sessions. |
| `cursor_secret` | `scripts/make_secrets.sh` | Key that signs result-page cursors. |
| `link_secret` | `scripts/make_secrets.sh` | Key of the share links. |
| `gotenberg_password` | `scripts/make_secrets.sh` | Password of the converter's own API. |
| `op_inference_key` | You | OpenProcessor key with the `inference` scope only, for OCR. |
| `anthropic_api_key` | You | Anthropic API key that Ask answers with. |
| `gate_secret` | `scripts/make_secrets.sh` | Shared with the sign-in gate; named by `OPENPAPERS_GATE_SECRET_FILE`. |
