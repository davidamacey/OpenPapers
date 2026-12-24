---
sidebar_position: 7
---

# Privacy

Documents, page images, text and the search index stay on your server.

## What leaves the house

Only to Anthropic, only when someone presses Ask: the question, and the text, title and page number of
up to 10 passages the asker may read. Never whole documents, never files, never `sensitive` documents,
never names of other people's documents. Nothing is sent during processing (no LLM tagging, no cloud
OCR). The API key is a secret file. The audit log records which documents were cited, never the
question.

## Logs

Logs never carry sign-in tokens, search words, questions, document text or file names.
