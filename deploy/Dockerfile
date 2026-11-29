# One image per package (report Part 3.2): build with `scripts/build_images.py`, which passes
# PACKAGE and EXTRAS. Images are built on a machine with internet and moved to the LAN host as a
# `docker save` tarball (owner decision D6), so nothing here runs on the host.

# Digest-pinned so a rebuild uses the same bytes; bump both together with the CI uv pin.
ARG PYTHON_IMAGE=python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.12.19@sha256:04d046b13e60d6bcec73cbc5e1cad25d680dea90c8573340950a0ac2d1aef424

FROM ${UV_IMAGE} AS uv

FROM ${PYTHON_IMAGE} AS deps
COPY --from=uv /uv /usr/local/bin/uv
ARG PACKAGE
ARG EXTRAS=""
# The venv is built at its final path: console scripts carry its interpreter path.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY packages ./packages
# Layer one, stage `deps`: third-party dependencies only (`--no-install-workspace`), so this
# layer is byte-identical for every release until `uv.lock` changes. The final image copies it
# as its own layer, so an update pulls only the changed code layer (owner ask, 2026-11-28).
RUN uv sync --locked --no-dev --no-install-workspace --package "${PACKAGE}" ${EXTRAS}

FROM deps AS build
# Layer two, stage `build`: this build's own packages, a few MB, installed as real wheels
# (not links). Rebuilt and downloaded on every release; nothing else is. The additions are
# staged into one directory that mirrors the venv layout: a single `COPY dir/.` of it keeps
# the structure (a `COPY dir* dest/` glob would flatten the directories' contents — found by
# the layer check of 2026-11-28) and lands as one small layer in the final image.
RUN uv sync --locked --no-dev --no-editable --package "${PACKAGE}" ${EXTRAS} \
    && mkdir -p /additions/bin /additions/lib/python3.12/site-packages \
    && cp -a /app/.venv/bin/dbig* /additions/bin/ \
    && cp -a /app/.venv/lib/python3.12/site-packages/dbig* /additions/lib/python3.12/site-packages/

FROM ${PYTHON_IMAGE}
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin dbig \
    # A new named volume copies these owners, so uid 10001 can write its own state there.
    && mkdir -p /data/bundles /data/snapshots /var/lib/dbig/state \
    && chown -R 10001:10001 /data /var/lib/dbig
COPY --from=deps /app/.venv /app/.venv
COPY --from=build /additions/. /app/.venv/
ENV PATH=/app/.venv/bin:${PATH} PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001
WORKDIR /var/lib/dbig
