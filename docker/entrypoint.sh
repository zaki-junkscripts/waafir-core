#!/bin/bash

# Display environment mode (for debugging)
echo "Environment mode: ${ENV:-not set}"

# Wait for database with better diagnostics
echo "🔍 Database connection check starting..."
echo "DB_HOST: ${DB_HOST}"
echo "DB_PORT: ${DB_PORT:-5432}"
echo "DB_USER: ${DB_USER:-}"
echo "DB_NAME: ${DB_NAME}"

# Test DNS resolution first
echo "Testing DNS resolution for ${DB_HOST}..."
if nslookup "${DB_HOST}" > /dev/null 2>&1; then
  echo "✅ DNS resolution successful"
  nslookup "${DB_HOST}" | head -5
else
  echo "❌ DNS resolution failed"
fi

# Test basic network connectivity
echo "Testing network connectivity to ${DB_HOST}:${DB_PORT:-5432}..."
if timeout 5 bash -c "echo > /dev/tcp/${DB_HOST}/${DB_PORT:-5432}" 2>/dev/null; then
  echo "✅ Network connectivity successful"
else
  echo "❌ Network connectivity failed"
fi

# Wait for database with timeout and better error messages
MAX_ATTEMPTS=30
ATTEMPT=0
echo "Waiting for PostgreSQL to be ready (max ${MAX_ATTEMPTS} attempts)..."

until pg_isready -h "${DB_HOST}" -p "${DB_PORT:-5432}" -U "${DB_USER:-}" -d "${DB_NAME}" 2>&1; do
  ATTEMPT=$((ATTEMPT + 1))
  if [ $ATTEMPT -ge $MAX_ATTEMPTS ]; then
    echo "❌ Failed to connect to database after ${MAX_ATTEMPTS} attempts"
    echo "Last pg_isready output:"
    pg_isready -h "${DB_HOST}" -p "${DB_PORT:-5432}" -U "${DB_USER:-}" -d "${DB_NAME}" 2>&1 || true
    echo "Attempting to show network diagnostics:"
    # Ping requires special permissions in containers, skip if it fails
    timeout 2 ping -c 2 "${DB_HOST}" 2>&1 || echo "Ping not available (requires cap_net_raw or setuid)"
    exit 1
  fi
  echo "[Attempt ${ATTEMPT}/${MAX_ATTEMPTS}] Waiting for database..."
  sleep 2
done

echo "✅ Database is ready!"

# Create cache table (idempotent check automated by Django or ignore error)
python manage.py createcachetable || true

# Run migrations
python manage.py migrate

# Setup Stripe subscription plans (idempotent - safe to run multiple times)
echo "Setting up Stripe subscription plans..."
python manage.py setup_stripe_plans

# Setup AI Prompts (Idempotent)
echo "Setting up AI Prompts..."
python manage.py setup_ai_prompts

# Collect static files
python manage.py collectstatic --noinput

# Start Gunicorn with increased timeout for large file uploads and better error logging
exec gunicorn --bind 0.0.0.0:8000 --workers 3 --timeout 600 --graceful-timeout 600 --log-level info --access-logfile - --error-logfile - --capture-output --enable-stdio-inheritance waafir.wsgi:application
