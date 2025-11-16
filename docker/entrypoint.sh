#!/bin/bash

# Check if this is a Django service (has DB environment variables)
# OnlyOffice and other services don't need database connection
if [ -n "${DB_HOST:-}" ] && [ -n "${DB_NAME:-}" ]; then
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

  # Run migrations
  python manage.py migrate

  # Collect static files
  python manage.py collectstatic --noinput

  # Start Gunicorn
  exec gunicorn --bind 0.0.0.0:8000 --workers 3 --timeout 60 waafir.wsgi:application
else
  # No database required (e.g., OnlyOffice service)
  echo "ℹ️  No database configuration found. Skipping database connection check."
  echo "This service does not require a database connection."
  
  # Check if this is a Django app (has manage.py)
  if [ -f "manage.py" ]; then
    echo "⚠️  Warning: Django app detected but no database configuration."
    echo "Starting Gunicorn anyway (may fail if database is required)..."
    exec gunicorn --bind 0.0.0.0:8000 --workers 3 --timeout 60 waafir.wsgi:application
  else
    echo "ℹ️  Non-Django service. Exiting entrypoint (container should have its own CMD)."
    exec "$@"
  fi
fi