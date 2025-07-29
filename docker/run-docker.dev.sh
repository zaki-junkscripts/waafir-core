#!/bin/bash

# Change to parent directory (project root)
cd "$(dirname "$0")/.."

# Build the Docker image using Dockerfile in docker folder
docker build --no-cache -f docker/Dockerfile -t waafir-app .

# Run the container
docker run -d \
  -p 8000:8000 \
  -v $(pwd):/app \
  -v media:/app/media \
  -v logs:/app/logs \
  --env-file .env \
  --add-host=host.docker.internal:host-gateway \
  --name waafir-app \
  --restart always \
  waafir-app