#!/bin/bash

# Script to run Django migrations in Docker containers
# Usage: ./docker/run-migrations.sh

set -e  # Exit on error

echo "🔍 Checking migration status..."

# Check if we're in a docker-compose environment
if docker compose ps app > /dev/null 2>&1; then
    echo "✅ Docker Compose environment detected"
    
    # Check if container is running
    if docker compose ps app | grep -q "Up"; then
        echo "✅ Container is running"
        echo ""
        echo "📋 Checking current migration status..."
        docker compose exec app python manage.py showmigrations core
        
        echo ""
        echo "🚀 Running migrations..."
        docker compose exec app python manage.py migrate
        
        echo ""
        echo "✅ Migrations completed!"
    else
        echo "❌ Container 'app' is not running"
        echo "Starting container first..."
        docker compose up -d app
        
        echo "Waiting for container to be ready..."
        sleep 5
        
        echo "📋 Checking current migration status..."
        docker compose exec app python manage.py showmigrations core
        
        echo ""
        echo "🚀 Running migrations..."
        docker compose exec app python manage.py migrate
        
        echo ""
        echo "✅ Migrations completed!"
    fi
else
    # Try regular docker command
    if docker ps --format '{{.Names}}' | grep -q "waafir-app"; then
        echo "✅ Docker container 'waafir-app' detected"
        echo ""
        echo "📋 Checking current migration status..."
        docker exec waafir-app python manage.py showmigrations core
        
        echo ""
        echo "🚀 Running migrations..."
        docker exec waafir-app python manage.py migrate
        
        echo ""
        echo "✅ Migrations completed!"
    else
        echo "❌ No running containers found"
        echo "Please ensure your Docker container is running first"
        exit 1
    fi
fi
