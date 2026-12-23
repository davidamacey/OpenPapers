# syntax=docker/dockerfile:1
# Build context: the repository root (.dockerignore lets in only what is copied here).
# One image for the API, the worker, the scheduler and the migrations: the Python packages, the
# Rust engine, PDFium and the OCR tools (docs/design/00_plan.md sections 7 and 8).
# Provenance: copied from OpenSuite's backend/Dockerfile (commit 4752f1a).

# The pin of engine/rust-toolchain.toml; the variable stops rustup fetching the components that
# file lists for development.
FROM rust:1.100.0-slim-trixie@sha256:24516ae4487ab804e3db145c93f7240e58e225587ab9b7c62ea31a218727bf67 AS engine
ENV RUSTUP_TOOLCHAIN=1.100.0
# cmake, make and nasm build the libjpeg-turbo that turbojpeg-sys carries; its licence texts are
# taken from those sources. Debian removes old package versions; the base digest fixes the release.
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends cmake libheif-dev make nasm pkg-config \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY engine/ ./
RUN --mount=type=cache,target=/usr/local/cargo/registry \
    cargo build --release --locked -p papers_cli \
    && install -D target/release/papers-engine /out/papers-engine \
    && version="$(sed -n '/^name = "turbojpeg-sys"$/{n;s/^version = "\(.*\)"$/\1/p;}' Cargo.lock)" \
    && source="$(echo /usr/local/cargo/registry/src/*/turbojpeg-sys-"$version"/libjpeg-turbo)" \
    && install -D -m 644 -t /out/licenses/libjpeg-turbo "$source/LICENSE.md" "$source/README.ijg"

# PDFium, fetched and checksummed by the script that development and CI use.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS pdfium
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*
COPY scripts/fetch_pdfium.sh /usr/local/bin/fetch_pdfium.sh
RUN fetch_pdfium.sh /opt/pdfium \
    && rm -rf /opt/pdfium/include

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS build
WORKDIR /app
COPY backend/requirements.txt ./
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt \
    && /opt/venv/bin/pip uninstall -y pip

FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS runtime
# The key that signs PostgreSQL's own apt repository (https://wiki.postgresql.org/wiki/Apt),
# fingerprint B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8.
ADD --chmod=644 --checksum=sha256:0144068502a1eddd2a0280ede10ef607d1ec592ce819940991203941564e8e76 \
    https://www.postgresql.org/media/keys/ACCC4CF8.asc /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc
# Ghostscript and Tesseract are what OCRmyPDF runs; libheif is linked by the engine; util-linux has
# prlimit, which bounds the engine; pg_dump 18 makes the nightly backup of a PostgreSQL 18. The
# upgrade takes the Debian security fixes the pinned base predates. Then the package installer is
# removed.
# Compose runs the app with the group of the secret files' owner (1000 by default). Celery takes a
# group without an entry for a superuser's and warns at every start, so that one gets a name.
# hadolint ignore=DL3008,DL3005
RUN echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        ghostscript libheif-plugin-libde265 libheif1 postgresql-client-18 \
        tesseract-ocr tesseract-ocr-eng util-linux \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && groupadd --gid 1000 owner \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
# The engine loads PDFium at run time from the system's library path; its licences stay beside it.
COPY --from=pdfium /opt/pdfium /opt/pdfium
COPY --from=engine /out/papers-engine /usr/local/bin/papers-engine
# The notices of what the image ships (PDFium's are in /opt/pdfium).
COPY --from=engine /out/licenses /usr/share/doc/openpapers/licenses
COPY LICENSE NOTICE ATTRIBUTION.md /usr/share/doc/openpapers/
# A library the engine or PDFium needs and the image lacks fails the build, not the first document.
RUN ln -s /opt/pdfium/lib/libpdfium.so /usr/local/lib/libpdfium.so \
    && ldconfig \
    && ldd /usr/local/bin/papers-engine /usr/local/lib/libpdfium.so > /tmp/ldd.txt \
    && ! grep 'not found' /tmp/ldd.txt \
    && rm /tmp/ldd.txt
# `alembic upgrade head` runs from this folder, so its ini comes along.
COPY backend/openpapers ./openpapers
COPY backend/alembic.ini ./
# The one script run inside a container: it makes the accounts.
COPY scripts/add_person.py scripts/make_service_token.py ./scripts/
# Compose runs the app as the owner of the secret files, a user with no home folder here.
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER 10001
# scripts/release/build_push.sh passes the release's version.
ARG VERSION=dev
LABEL org.opencontainers.image.title="openpapers-api" \
      org.opencontainers.image.description="OpenPapers API, worker, scheduler and migrations" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.source="https://github.com/davidamacey/OpenPapers" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
CMD ["uvicorn", "--factory", "openpapers.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
