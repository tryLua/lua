# ============================================================
# Lua API - Production Dockerfile
# ============================================================

# Shared dependency list (used in builder + runtime)
ARG PLAYWRIGHT_DEPS="libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 libpangocairo-1.0-0 libpango-1.0-0 libcairo2 libatspi2.0-0 libx11-xcb1 libgtk-3-0"
FROM python:3.11-slim as builder

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Set working directory
WORKDIR /app

# Install system dependencies including Node.js (required for Prisma CLI)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    openssl \
    libssl-dev \
    ca-certificates \
    # Playwright/Chromium deps (builder stage)
    $PLAYWRIGHT_DEPS \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first (for better caching)
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browser (Chromium)
RUN python -m playwright install chromium

# Copy prisma schema and migrations
COPY prisma ./prisma

# Generate Prisma client
RUN python -m prisma generate
RUN python -m prisma py fetch

# Copy application code
COPY src ./src

# Copy migration entrypoint script
COPY docker-entrypoint.sh .
RUN chmod +x docker-entrypoint.sh

# ============================================================
# Final Production Image
# ============================================================
FROM python:3.11-slim

# Re-declare for this stage
ARG PLAYWRIGHT_DEPS

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

WORKDIR /app

# Install runtime dependencies including Node.js for Prisma
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    openssl \
    ca-certificates \
    curl \
    # Playwright/Chromium deps (runtime)
    $PLAYWRIGHT_DEPS \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# Copy Python dependencies from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /root/.cache/prisma-python /root/.cache/prisma-python
COPY --from=builder /root/.cache/ms-playwright /root/.cache/ms-playwright
COPY --from=builder /app/prisma ./prisma
COPY --from=builder /app/src ./src
COPY --from=builder /app/docker-entrypoint.sh .

# Expose port (Cloud Run uses 8080 by default)
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" || exit 1

# Run with migration entrypoint
ENTRYPOINT ["./docker-entrypoint.sh"]
