# Recorded service answers: provenance

Every file here is **synthetic**: written by hand or by docling-core's own classes to the shape the
pinned versions document. Nothing was captured from a running service, and no file holds anybody's
document. Replace one with a real recording (and say so here) when a wave has the service.

| File | Shape taken from |
| --- | --- |
| `docling/submit.json`, `docling/status.json` | docling-serve v1.43.0 `docs/usage.md` (async API) and `docling_serve/app.py` |
| `docling/result.json` | the same; `document.json_content` was made with docling-core 2.110.0 (`add_page`, `add_text`), one box from each coordinate origin |
| `docling/not_found.json` | the 404 detail of `docling_serve/app.py` `task_result` |
| `gotenberg/converted.pdf` | a minimal one-page PDF, not Gotenberg's output |
| `gotenberg/errors.json` | gotenberg v9.16.0 `pkg/modules/libreoffice/routes.go` and `pkg/modules/pdf/formdata.go` |
| `tika/rmeta.json` | Apache Tika server wiki, `/rmeta/text` |
