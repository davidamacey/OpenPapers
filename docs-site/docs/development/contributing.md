---
sidebar_position: 1
---

# Contributing

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
(cd frontend && npm ci)
(cd docs-site && npm ci)
.venv/bin/pre-commit install
```

Rust is pinned by `engine/rust-toolchain.toml`; `cargo-deny` and
[hadolint](https://github.com/hadolint/hadolint/releases/tag/v2.17.0) 2.17.0 must be on your `PATH`.

- A wire change is the Pydantic models, `contracts/openapi.json`
  (`PYTHONPATH=backend .venv/bin/python -m openpapers.export_openapi`) and `npm run types`, in one
  commit.
- An engine output change is the Rust types, `contracts/engine/` and the Python models, in one commit.
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/); hooks are never
  skipped.
- The repository is public: no LAN addresses, host names, e-mail addresses, personal names,
  credentials or documents of your own in anything you commit.
