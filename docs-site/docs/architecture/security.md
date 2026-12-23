---
sidebar_position: 6
---

# Security

OpenPapers holds private papers and is meant for a home network. Do not expose it to the internet.

- A person reads only what they own or what was shared with them; a document outside that answers
  "not found", so that nobody learns it exists.
- Uploads are untrusted input: the type is read from the bytes, processing runs under memory and time
  limits, and nothing uploaded is executed. Files are served sandboxed.
- Gotenberg converts untrusted files with no route to any network, with scripts and macros off.
- Containers run without root (PostgreSQL's entrypoint aside), with a read-only file system and no
  extra privileges.
- Secrets are files. Logs never carry tokens, search words, questions, document text or file names.
- What Ask sends out is on the [privacy page](privacy.md).
