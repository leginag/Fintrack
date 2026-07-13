# Stage 1: build the frontend
FROM node:22-alpine AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: runtime. Everything is baked in at build time — the container makes
# no downloads at startup; the only runtime network use is price fetches to
# Yahoo Finance.
FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY overrides/holdings.example.json ./holdings.example.json
COPY --from=frontend /fe/dist ./static
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENV DATA_DIR=/data \
    STATIC_DIR=/app/static \
    TZ=Europe/Berlin \
    PYTHONUNBUFFERED=1

VOLUME /data
EXPOSE 7117

HEALTHCHECK --interval=60s --timeout=10s --start-period=30s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:7117/api/health', timeout=5)"

ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "7117"]
