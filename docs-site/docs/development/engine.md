---
sidebar_position: 4
---

# Working on the engine

The workspace is `engine/`, one crate per concern, and the binary is `papers-engine`.

```bash
scripts/fetch_pdfium.sh                                  # the pinned PDFium, checked by sha256
export LD_LIBRARY_PATH="$PWD/.claude/tmp/pdfium/lib"
cd engine
cargo test --workspace --locked
cargo clippy --workspace --all-targets --locked -- -D warnings
cargo deny check licenses bans sources
```

The libheif development headers must be installed. `unsafe` code is forbidden, and `unwrap` and
`expect` are kept to tests.
