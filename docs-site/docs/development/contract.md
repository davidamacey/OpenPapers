---
sidebar_position: 3
---

# Contracts

Two contracts are generated from code and committed. Change the code and the generated files in one
commit; a hook fails when they differ.

## The API

The Pydantic models make `contracts/openapi.json`, and the web app's types are made from that:

```bash
PYTHONPATH=backend .venv/bin/python -m openpapers.export_openapi
(cd frontend && npm run types)
.venv/bin/python scripts/docs_reference.py
```

## The engine

The Rust types make `contracts/engine/*.schema.json` (`papers-engine schema`), and the Python models
of the worker are generated from those schemas with `datamodel-code-generator`.
