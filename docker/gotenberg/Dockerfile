# syntax=docker/dockerfile:1
# Gotenberg at the pinned release, with the Debian security updates its image was built before.
# Gotenberg 9.16.0 ships Chromium 156.0.8078.149; Debian's security archive has .159, which fixes
# CRITICAL and HIGH findings the Trivy gate fails on (the owner's ruling of 2026-12-23: patch here
# rather than wait for an upstream release). Drop this image for the plain pinned one when a
# Gotenberg release carries the fixes: scripts/release/trivy_gate.sh then passes on it.
# Gotenberg's Dockerfile installs Chromium the same way:
# https://github.com/gotenberg/gotenberg/blob/main/build/Dockerfile
ARG BASE=gotenberg/gotenberg:9.16.0@sha256:bb1516dc41ef6cfdea4a38101db56613d21238c6e7bd4cc0066c054a83634c1d
FROM ${BASE}
USER root
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*
# The base image's own user, gotenberg (any user ID with group 0 also works, as compose runs it).
USER 1001:1001
LABEL org.opencontainers.image.title="openpapers-gotenberg" \
      org.opencontainers.image.description="Gotenberg with current Debian security updates, for OpenPapers"
