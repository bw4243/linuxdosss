# Multi-stage build for optimized production image with ARM support
# Ensure base image matches the target platform (arm64/amd64)
ARG TARGETPLATFORM
FROM --platform=$TARGETPLATFORM python:3.11-slim as base

# Set platform arguments (available from buildx)
ARG TARGETPLATFORM
ARG BUILDPLATFORM
ARG TARGETARCH

RUN echo "Building on $BUILDPLATFORM, targeting $TARGETPLATFORM"

# Install system dependencies for both x86_64 and ARM64
RUN apt-get update && apt-get install -y \
    curl \
    wget \
    gnupg \
    ca-certificates \
    cron \
    fonts-liberation \
    libasound2 \
    libatk-bridge2.0-0 \
    libatk1.0-0 \
    libatspi2.0-0 \
    libcups2 \
    libdbus-1-3 \
    libdrm2 \
    libgtk-3-0 \
    libnspr4 \
    libnss3 \
    libwayland-client0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
    xvfb \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers with architecture-specific handling
RUN if [ "$TARGETARCH" = "arm64" ]; then \
        echo "Installing Playwright for ARM64..."; \
        playwright install --with-deps chromium || \
        (echo "Native ARM64 Chromium not available, using alternative approach" && \
         PLAYWRIGHT_BROWSERS_PATH=/opt/playwright playwright install chromium); \
    else \
        echo "Installing Playwright for x86_64..."; \
        playwright install --with-deps chromium; \
    fi

# Verify Playwright installation
RUN python -c "from playwright.sync_api import sync_playwright; print('Playwright installation verified')"

# Copy application code
COPY linuxdo/ ./linuxdo/
COPY .env.example ./

# Create data directories
RUN mkdir -p /app/data /app/user_data \
    && chmod 755 /app/data /app/user_data

# Create non-root user for security
RUN groupadd -r appuser && useradd -r -g appuser appuser \
    && chown -R appuser:appuser /app \
    && mkdir -p /home/appuser \
    && chown -R appuser:appuser /home/appuser

# Switch to non-root user
USER appuser

# Set environment variables
ENV ENVIRONMENT=production
ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

# Health check
HEALTHCHECK --interval=5m --timeout=30s --start-period=1m --retries=3 \
    CMD python -m linuxdo.cli health || exit 1

# Default command
CMD ["python", "-m", "linuxdo.cli", "run"]
