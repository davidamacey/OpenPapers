---
sidebar_position: 5
---

# Working in lanes

Larger changes are split into lanes that touch no file in common. Each lane is its own branch and
worktree under `.claude/worktrees/`, runs light checks only (format, lint, types, unit and contract
tests) and lists the database and browser tests it could not run. The branches are merged with merge
commits and one full test wave (`scripts/wave.sh all`) runs on the merged tree.

Give each lane its own Rust build folder (`CARGO_TARGET_DIR`) and remove it after the merge.
