---
sidebar_position: 2
---

# Processing pipeline

An upload is queued and processed by the `worker` in steps. Each step can safely run again.

| Step | What |
| --- | --- |
| store | the file is hashed and placed in the store; the same content is kept once |
| analyze | the type, pages, words and lines with their boxes, page images and thumbnails |
| convert | a file that is not a PDF becomes one (Gotenberg), and is analyzed again |
| ocr | pages with no text are read (OCRmyPDF with Tesseract) |
| layout | headings and tables (Docling), one document at a time |
| chunk | the text is cut into passages that remember their page and boxes |
| embed | each passage gets a vector for search by meaning |

Without Docling, passages are built from the lines on the page: documents stay searchable, without
table and heading structure.

Every step has a bound: upload size, page count, time and memory of the engine, and a time limit for
each outside service.
