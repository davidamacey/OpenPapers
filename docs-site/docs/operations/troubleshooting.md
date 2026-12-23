---
sidebar_position: 3
---

# Troubleshooting

## The stack does not start

A folder that a container mounts is missing. The store, its `staging/` folder, `backups/` beside the
store and the model folder must exist; none is created for you. See [install](../getting-started/install.md).

## Sign-in is refused

The address in the browser must be the one in `ORIGIN`, scheme and port included.

## A document failed

Open it: the processing panel names the step and a short code, and **Process again** runs it from the
step that failed.

| Code | Meaning |
| --- | --- |
| `too_many_pages` | over `OPENPAPERS_MAX_PAGES` |
| `engine_timeout`, `engine_limit` | over `OPENPAPERS_ENGINE_TIMEOUT_S` or `OPENPAPERS_ENGINE_MEMORY_MB` |
| `gotenberg_unavailable`, `docling_unavailable`, `tika_unavailable` | that service did not answer; it is tried again |
| `tika_refused`, `tika_answer` | Tika could not read the file |
| `tika_too_long` | the file holds more than can be taken in |

## Search finds words but not meaning

The embedding model was not found. Run `scripts/fetch_embed_model.sh` and check
`OPENPAPERS_MODELS_DIR`.

## Ask is not available

There is no `anthropic_api_key` [secret](../getting-started/secrets.md).
