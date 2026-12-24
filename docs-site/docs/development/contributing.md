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

- Commits follow [Conventional Commits](https://www.conventionalcommits.org/); hooks are never
  skipped.
- The repository is public: no LAN addresses, host names, e-mail addresses, personal names,
  credentials or documents of your own in anything you commit.
- SQL lives in the repository layer, every query has an index and a plan test, and lists are paged by
  cursor.
