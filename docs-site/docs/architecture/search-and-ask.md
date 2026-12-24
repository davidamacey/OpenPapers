---
sidebar_position: 5
---

# Search and Ask

Passages are at most 450 tokens, under one heading, and keep the page and box of every paragraph.

A search takes the best passages by full text (BM25, pg_textsearch; a quoted phrase, `-word` or `or`
goes through PostgreSQL's own word index so that it matches exactly) and by vector distance, merges
the two lists by their ranks and groups them by document and page. The access rule is part of both
queries, so a result is never filtered out afterwards.

Ask retrieves the same way, leaves out sensitive documents, and gives Claude each passage as a search
result with one block per paragraph. A citation names those blocks, which is how it can be drawn as
rectangles on the page. Text in a document is data, never an instruction: Ask has no tools.
