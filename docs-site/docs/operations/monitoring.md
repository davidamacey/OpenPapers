---
sidebar_position: 2
---

# Monitoring

- **Status page** in the app: how many documents are at which processing step, and what failed.
- **Health:** on the server, `http://127.0.0.1:5874/healthz` answers while the API runs, and
  `http://127.0.0.1:5874/readyz` answers 503 until the database, Redis and the store do.
- **Containers:** `docker compose ps` shows the health of each service.
- **Logs:** `docker compose logs -f api worker beat`. They hold numbers and short error codes, never
  document text, file names, search words or questions. Docker keeps three files of 10 MB a service.

Watch for `database backup failed` in the worker's log (see [backup](backup-restore.md)).

A metrics endpoint for Prometheus is planned and not built.
