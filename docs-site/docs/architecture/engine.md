---
sidebar_position: 3
---

# Engine

`papers-engine` is the Rust command line that the worker runs once per job: the content store, file
type sniffing, page text and images with PDFium, image handling, e-mail unpacking and folder scanning.

It is a separate process so that a hostile file can only take down its own run, under a memory limit
and a timeout. PDFium is not thread-safe, so parallel work means parallel processes.

A run prints one JSON document; logs go to standard error. The exit code says what happened: 0 done,
2 bad arguments, 3 the input was refused (encrypted, too big, a bomb), 4 a limit was hit, 5 an
internal error.
