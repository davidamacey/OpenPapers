---
sidebar_position: 2
---

# Security

OpenPapers holds private papers and is meant for a home network. Do not expose it to the internet.

These are the rules the design holds to. The routes that would serve documents are not built yet.

- A person reads only what they own or what was shared with them; a document outside that answers
  "not found", so that nobody learns it exists.
- Uploads are untrusted input: the type is read from the bytes, processing runs under memory and time
  limits, and nothing uploaded is executed.
- Secrets are files. Logs never carry tokens, search words, questions, document text or file names.
- Ask sends only the question and up to ten passages the asker may read to Anthropic, never whole
  documents and never a document tagged `sensitive`.
