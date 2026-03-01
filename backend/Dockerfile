# ═══════════════════════════════════════════════════════════════════════
# Flash Navigator — Backend Dockerfile
# ═══════════════════════════════════════════════════════════════════════
# Multi-stage build for the Python/FastAPI + Playwright backend.
# Installs Chromium headless for browser automation on Cloud Run.
#
# Build:  docker build -t flash-navigator-backend ./backend
# Run:    docker run -p 8080:8080 --env-file .env flash-navigator-backend
# ═══════════════════════════════════════════════════════════════════════

FROM python:3.12-slim AS base

# ── System dependencies for Playwright Chromium ──────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Core browser deps
    wget gnupg ca-certificates curl \
    # Font rendering
    fonts-liberation fonts-noto-color-emoji \
    # Chromium shared library deps
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libcairo2 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgbm1 \
    libglib2.0-0 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libpango-1.0-0 \
    libx11-6 \
    libx11-xcb1 \
    libxcb1 \
    libxcomposite1 \
    libxdamage1 \
    libxext6 \
    libxfixes3 \
    libxrandr2 \
    libxshmfence1 \
    xdg-utils \
    && rm -rf /var/lib/apt/lists/*

# ── Python dependencies ──────────────────────────────────────────────
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ── Install Playwright Chromium ──────────────────────────────────────
# System deps are already installed above; skip --with-deps to avoid
# a redundant apt-get run against a wiped /var/lib/apt/lists cache.
RUN playwright install chromium

# ── Copy application code ────────────────────────────────────────────
COPY . .

# ── Cloud Run expects PORT 8080 ──────────────────────────────────────
ENV PORT=8080
EXPOSE 8080

# ── Health check ─────────────────────────────────────────────────────
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8080/health || exit 1

# ── Start the server ─────────────────────────────────────────────────
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1"]
