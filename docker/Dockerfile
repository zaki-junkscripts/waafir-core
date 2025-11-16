# Use Python 3.11 slim image as base
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV DJANGO_SETTINGS_MODULE=waafir.settings

# Set work directory
WORKDIR /app

# Install system dependencies (cached layer - rarely changes)
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        postgresql-client \
        libpq-dev \
        gcc \
        g++ \
        libmagic1 \
        libffi-dev \
        libssl-dev \
        curl \
        unzip \
        libreoffice \
        libreoffice-writer \
        libreoffice-calc \
        default-jre-headless \
        dnsutils \
        iputils-ping \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Install Python dependencies (cached layer - only rebuilds when requirements.txt changes)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip setuptools wheel \
    && pip install --no-cache-dir -r requirements.txt

# Copy project (this layer changes frequently, so it's last)
COPY . .

# Extract PDF.js build files if they don't exist
RUN if [ ! -d "/app/static/pdfjs/build" ]; then \
    cd /app/static/pdfjs && \
    unzip -o pdfjs-4.0.379-dist.zip "build/*"; \
    fi

# Make entrypoint.sh executable
RUN chmod +x ./docker/entrypoint.sh

# Create non-root user
RUN adduser --disabled-password --gecos '' --uid 1000 appuser

# Create necessary directories and set permissions
RUN mkdir -p /app/logs /app/media /app/staticfiles /tmp/django_cache \
    && chown -R appuser:appuser /app /tmp/django_cache

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/ || exit 1

# Use entrypoint script
ENTRYPOINT ["./docker/entrypoint.sh"]