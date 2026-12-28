FROM --platform=$BUILDPLATFORM docker.io/library/node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
COPY backend/wstg_checklist.json ../backend/wstg_checklist.json
COPY backend/scripts/verify_wstg.mjs ../backend/scripts/verify_wstg.mjs
COPY backend/guides/wstg/ ../backend/guides/wstg/
COPY backend/guides/wstg-manifest.json ../backend/guides/wstg-manifest.json
RUN npm run build

FROM docker.io/library/python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
WORKDIR /app

# A fixed repository timestamp pins the complete apt dependency graph on both architectures.
ARG DEBIAN_SNAPSHOT=20261220T000000Z
RUN rm -f /etc/apt/sources.list.d/debian.sources && \
    printf 'deb [check-valid-until=no] https://snapshot.debian.org/archive/debian/%s/ bookworm main\ndeb [check-valid-until=no] https://snapshot.debian.org/archive/debian-security/%s/ bookworm-security main\n' "$DEBIAN_SNAPSHOT" "$DEBIAN_SNAPSHOT" > /etc/apt/sources.list && \
    apt-get update && \
    apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core && \
    dpkg-query -W > /usr/local/share/redledger-apt-packages.txt && \
    rm -rf /var/lib/apt/lists/*

COPY backend/requirements*.lock ./backend/
RUN python -m venv /opt/semgrep && \
    /opt/semgrep/bin/pip install --no-cache-dir --only-binary=:all: --require-hashes -r backend/requirements-semgrep.lock && \
    /opt/semgrep/bin/pip check
RUN pip install --no-cache-dir --require-hashes -r backend/requirements-build.lock && \
    pip install --no-cache-dir --no-build-isolation --require-hashes -r backend/requirements.lock && \
    pip check

COPY backend/ ./backend/
RUN python backend/scripts/verify_semgrep_rules.py
COPY --from=frontend-build /app/frontend/dist ./frontend/dist
COPY scripts/container-entrypoint.sh /usr/local/bin/redledger-entrypoint

ENV DATA_DIR=/app/data \
    SCAN_DIR=/app/data/scan \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/app/data \
    XDG_CACHE_HOME=/tmp/redledger-cache \
    REDLEDGER_SEMGREP_BINARY=/opt/semgrep/bin/semgrep \
    SEMGREP_SEND_METRICS=off \
    SEMGREP_ENABLE_VERSION_CHECK=0
RUN groupadd --gid 10001 redledger && \
    useradd --uid 10001 --gid 10001 --no-create-home --home-dir /app/data redledger && \
    mkdir -p /app/data && chown 10001:10001 /app/data && chmod 700 /app/data && \
    chmod 555 /usr/local/bin/redledger-entrypoint && \
    find /app/backend /app/frontend -type d -exec chmod 555 {} + && \
    find /app/backend /app/frontend -type f -exec chmod 444 {} +
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).read()"]
ENTRYPOINT ["redledger-entrypoint"]
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
