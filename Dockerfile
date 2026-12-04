# ---------- Étape 1 : build des dépendances Python ----------
FROM python:3.12-slim-bookworm AS builder
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Étape 2 : image finale ----------
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HOME=/home/umbrella_user TMPDIR=/tmp/umbrella NUMBA_CACHE_DIR=/tmp/numba_cache \
    PYTHONPATH=/app OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

# Java est requis par tabula-py (PDF -> Excel)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl \
    tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng ghostscript poppler-utils \
    libreoffice-writer libreoffice-calc libreoffice-impress default-jre-headless \
    fonts-liberation fonts-dejavu \
    libgl1 libglib2.0-0 libgdk-pixbuf2.0-0 libpango-1.0-0 libharfbuzz0b libpangoft2-1.0-0 \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 umbrella_user \
    && mkdir -p /app /tmp/umbrella /tmp/umbrella_scans /tmp/libreoffice /tmp/numba_cache \
    && chown -R umbrella_user:umbrella_user /app /tmp/umbrella /tmp/umbrella_scans /tmp/libreoffice /tmp/numba_cache

WORKDIR /app
COPY --from=builder /install /usr/local
COPY --chown=umbrella_user:umbrella_user . .

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -fs http://localhost:${PORT:-10000}/health || exit 1

USER umbrella_user
EXPOSE 10000

# --forwarded-allow-ips : derrière le proxy Render, pour que les URLs (QR code de scan) soient en https
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --limit-concurrency 40 --timeout-keep-alive 120 --proxy-headers --forwarded-allow-ips='*' --no-access-log --log-level warning"]
