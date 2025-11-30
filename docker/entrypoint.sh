#!/bin/bash

# Display environment mode (for debugging)
echo "Environment mode: ${ENV:-not set}"

# Wait for database (simple check, adjust as needed)
until pg_isready -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}"; do
  echo "Waiting for database..."
  sleep 2
done

# Run migrations
python manage.py migrate

# Collect static files
python manage.py collectstatic --noinput

# Start Gunicorn with increased timeout for large file uploads
exec gunicorn --bind 0.0.0.0:8000 --workers 3 --timeout 600 --graceful-timeout 600 waafir.wsgi:application