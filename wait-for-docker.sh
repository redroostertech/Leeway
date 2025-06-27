#!/bin/bash

echo "Waiting for Docker Desktop to be ready..."
echo "This may take 30-60 seconds..."

max_attempts=30
attempt=0

while [ $attempt -lt $max_attempts ]; do
    if docker ps >/dev/null 2>&1; then
        echo "✅ Docker is ready!"
        docker --version
        docker-compose --version
        exit 0
    fi
    
    echo -n "."
    sleep 2
    attempt=$((attempt + 1))
done

echo ""
echo "❌ Docker failed to start within $((max_attempts * 2)) seconds"
echo "Please check Docker Desktop status manually"
exit 1