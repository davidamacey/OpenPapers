---
sidebar_position: 5
---

# Ask

Ask a question in plain words. The answer is written by Claude from passages of your documents, and
each claim carries a numbered citation that opens the page with the passage highlighted. When the
passages do not answer the question, the answer says so.

Ask needs an `anthropic_api_key` [secret file](../getting-started/secrets.md). Without one it is off.

## What leaves the house

Only to Anthropic, only when someone presses Ask: the question, and the text, title and page number of
up to 10 passages the asker may read. Never whole documents, never files, never `sensitive` documents,
never names of other people's documents. Nothing is sent during processing (no LLM tagging, no cloud
OCR). The API key is a secret file. The audit log records which documents were cited, never the
question.
