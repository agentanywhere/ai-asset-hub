# Community AI Asset Hub backend (multi-stage)
# Builder compiles native deps; runtime runs as non-root without the toolchain.

FROM python:3.12-slim AS builder

WORKDIR /build

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    pkg-config \
    libxml2-dev \
    libxmlsec1-dev \
    xmlsec1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --prefix=/install --no-cache-dir -r requirements.txt


FROM python:3.12-slim AS runtime

WORKDIR /app

# Injected by the pipeline (exact tag, or git describe). Default "dev" so a local
# rebuild without --build-arg never ships a plausible-looking wrong version.
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/install/lib/python3.12/site-packages:/app \
    PATH=/install/bin:$PATH \
    PIP_NO_CACHE_DIR=1

# Runtime libs only (no build-essential / *-dev).
# Install the patched OpenSSL runtime packages for CVE-2026-14456 rather than
# carrying a scanner exemption for a vulnerability with an available fix.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libxml2 \
    libxmlsec1 \
    libxmlsec1-openssl \
    xmlsec1 \
    curl \
    && apt-get install -y --no-install-recommends \
       libssl3t64 openssl openssl-provider-legacy \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --home-dir /app --shell /usr/sbin/nologin appuser

COPY --from=builder /install /install
COPY . .
# Create the signing keystore directory before USER so a fresh named volume
# mounted at /app/.aihub inherits ownership from this image directory (uid 10001).
# /app/data/objects is the same for the opt-in filesystem storage backend
# (FILESYSTEM_ROOT); unused unless DEFAULT_STORAGE_BACKEND=filesystem.
# A checkout made with CRLF line endings (the Git for Windows default before
# .gitattributes pinned LF) gives the entrypoint a "#!/bin/sh\r" shebang, and
# the container then exits with "no such file or directory". Strip the CRs.
RUN sed -i 's/\r$//' /app/docker-entrypoint.sh \
    && chmod +x /app/docker-entrypoint.sh \
    && mkdir -p /app/.aihub /app/data/objects \
    && chown -R appuser:appuser /app \
    && chmod 0700 /app/data/objects

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

ENTRYPOINT ["/app/docker-entrypoint.sh"]
# Uvicorn closes idle keep-alive connections after 5 seconds by default.
# Measurements show pooled reuse succeeding at 1.0s and 4.0s, then failing at
# 5.2s; changing the timeout moves that failure window with it. Browsers and
# reverse proxies commonly retain idle connections for roughly 60 to 75
# seconds, so 120 seconds keeps the application server from closing first.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-keep-alive", "120"]
