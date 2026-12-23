# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- A household setting, off by default, that an administrator turns on in the settings to delete the
  stored original files when the trash is purged. A file anything else still uses is kept, and files
  in mounted library folders are never deleted. The trash page says which applies.
- The skeleton: API with `/healthz` and stubbed routes, settings, an empty web page, the compose
  stack, the engine workspace, synthetic test documents, the GovDocs1 file list, the phase-0 spike
  scripts, the guards, hooks and CI, and the documentation site.
- The processing services: worker, scheduler and a Gotenberg with no network route, and optional
  Docling and Tika services for installs without Hearth.
- The api image holds the Rust engine, PDFium, Tesseract, Ghostscript and libheif.
- Fake services for the browser tests, a benchmark step in the test wave, a check that the engine's
  schemas are current, and a scan of the pinned Gotenberg image.
- Documentation pages for installing, using, the architecture and development.
- Library folders indexed in place, a scanner folder, e-mail in over IMAP with filing rules, and
  their admin page.
- Tags and tag rules (any, all, exact, regex, fuzzy), tags at upload and on a document, tag and year
  filters in the library, document dates read from the text, and a page of documents that look alike
  with "newer version of".
