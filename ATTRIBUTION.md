# Third-party notices

Python, npm and Rust dependencies keep their own licences; they are pinned in
`backend/requirements.txt`, `frontend/package-lock.json` and `engine/Cargo.lock`, and the Rust ones
are checked against `engine/deny.toml`.

## PDFium

PDF files are read with [PDFium](https://pdfium.googlesource.com/pdfium/) through
[pdfium-render](https://github.com/ajrcarey/pdfium-render) (MIT or Apache-2.0). The PDFium library
is the build of [bblanchon/pdfium-binaries](https://github.com/bblanchon/pdfium-binaries) (packaging
MIT, Benoit Blanchon), downloaded by `scripts/fetch_pdfium.sh` and not stored in this repository.
PDFium is copyright 2014 The PDFium Authors, under the BSD-3-Clause and Apache-2.0 licences. That
download carries the licence texts of PDFium and of what it includes (abseil, agg23, dragonbox,
fast_float, FreeType, HarfBuzz, highway, ICU, Little CMS, libjpeg-turbo, OpenJPEG, libpng,
llvm-libc, simdutf, zlib) in its `licenses/` folder; an image that ships the library ships that
folder with it (`/opt/pdfium` in the `openpapers-api` image).

## libjpeg-turbo

`papers-engine` writes page images with [libjpeg-turbo](https://libjpeg-turbo.org/), built into the
binary from the sources carried by the `turbojpeg-sys` crate. It is under the IJG licence, the
modified (3-clause) BSD licence and the zlib licence: this software is based in part on the work of
the Independent JPEG Group. The `openpapers-api` image holds `LICENSE.md` and `README.ijg` of those
sources in `/usr/share/doc/openpapers/licenses/libjpeg-turbo/`.

## pg_textsearch

The `openpapers-postgres` image ranks word search with
[pg_textsearch](https://github.com/timescale/pg_textsearch) 1.6.1, copyright 2025-2026 Timescale,
Inc. d/b/a Tiger Data, under the PostgreSQL License. The image installs the project's release build
and holds its `LICENSE` and `NOTICE` in `/usr/share/doc/pg_textsearch/`.

## Test documents

`tests/fixtures/docs/` is written by `scripts/make_fixtures.py`; every person, address and company in
it is invented. The files `tests/corpus/govdocs1.tsv` names come from
[GovDocs1](https://digitalcorpora.org/corpora/file-corpora/files/) (Digital Corpora) and are not in
this repository.
