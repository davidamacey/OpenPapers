---
sidebar_position: 5
---

# Secrets

Secrets are files in `./secrets`, readable only by you (mode 600), git-ignored and mounted read-only
at `/run/secrets`. `scripts/make_secrets.sh` creates the random ones and never prints a value.

Two are keys that only you can get, and the app works without either:

- `anthropic_api_key`: without it there is no Ask.
- `op_inference_key`: an OpenProcessor key with the `inference` scope only, for reading scans on its
  graphics card. Without it Tesseract reads them on the CPU.

The full list is in the [configuration reference](../reference/configuration.md).
