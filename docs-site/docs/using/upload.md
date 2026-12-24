---
sidebar_position: 2
---

# Upload

Choose who can see the files and, if you like, give them tags; then pick files or drop them on the
page. The largest file is `OPENPAPERS_MAX_UPLOAD_MB` megabytes, and a document may have at most
`OPENPAPERS_MAX_PAGES` pages.

The type is read from the file's content, not from its name. PDFs, Office and OpenDocument files,
pictures and scans, e-mail messages and text files are turned into pages you can read in the browser.
Other formats have no pages: if a Tika server is set up (`OPENPAPERS_TIKA_URL`), their text is read
so that search finds them, and you can download the file. Ask does not use them.
Attachments of an e-mail become documents of their own under it.

Uploading a file you already have says so, shows the document you have and offers to keep both.

Scans and photos are read with Tesseract on the server, in English.

Tag a document `sensitive` to keep it out of [Ask](ask.md).
